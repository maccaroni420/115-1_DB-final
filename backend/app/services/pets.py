"""寵物檔案、體重與觀察、健康狀況、飲食歷程、回饋。

存取規則（每個函式都先經過 _authorize）：
  * USER  只能存取自己擁有的寵物
  * STAFF 只能存取所屬收容所照顧中的寵物，且帳號必須已啟用、收容所為合作狀態
寵物移轉給飼主後 shelter_id 變成 NULL，原收容所員工即無法再存取。
無權限時一律回 404，不透露該寵物是否存在。
"""
import datetime as dt

from ..db import demo_pause, transaction
from ..deps import require_active_staff
from ..errors import conflict, forbidden, invalid, not_found
from ..repositories import animals, pets
from . import rules

SPECIES_BY_KIND = {"狗": "DOG", "貓": "CAT"}
# 政府資料的體型只有小、中、大；建檔時作為成年後體型的預設值，由員工或飼主確認
SIZE_BY_BODYTYPE = {"SMALL": "SMALL", "MEDIUM": "MEDIUM", "BIG": "LARGE"}


def _check_adult_size(species, adult_size, expected_kg=None):
    """成年後體型只有犬可填；犬同時填了體型與預期成年體重時，體重須落在該體型的範圍內
    （範圍是規則表的參數 dog_size_kg，所以在程式檢查，不用 trigger）。"""
    if adult_size is not None and species != "DOG":
        raise invalid("只有犬需要填寫成年後體型", "ADULT_SIZE_DOG_ONLY")
    if species == "DOG" and adult_size and expected_kg is not None:
        rng = rules.size_range(adult_size)
        if expected_kg < rng["min"] or (rng["max"] is not None and expected_kg > rng["max"]):
            upper = f"{rng['max']:g}" if rng["max"] is not None else "以上"
            raise invalid(f"預期成年體重 {expected_kg:g} 公斤與所選體型不符（{rng['min']:g}–{upper} 公斤）",
                          "EXPECTED_WEIGHT_SIZE_MISMATCH")


def _authorize(conn, account, pet_id, *, for_update=False):
    if for_update:
        pets.get_for_update(conn, pet_id)
    pet = pets.get(conn, pet_id)
    if pet is None or pet["status"] == "DELETED":
        raise not_found("寵物")
    if account["role"] == "USER" and pet["owner_id"] == account["account_id"]:
        return pet
    if account["role"] == "STAFF" and pet["shelter_id"] is not None \
            and pet["shelter_id"] == account["shelter_id"]:
        require_active_staff(account)
        return pet
    raise not_found("寵物")


def _check_breed(conn, breed_id):
    species = pets.breed_species(conn, breed_id)
    if species is None:
        raise invalid("找不到所選的品種", "BREED_NOT_FOUND")
    return species


# ---------------------------------------------------------------- 寵物

def list_mine(account, page=None, q=None):
    with transaction() as conn:
        if account["role"] == "USER":
            items = pets.list_by_owner(conn, account["account_id"])
            return items, len(items)
        if account["role"] == "STAFF":
            require_active_staff(account)
            return pets.list_by_shelter(conn, account["shelter_id"], limit=page.limit,
                                        offset=page.offset, q=q)
    raise forbidden()


def create(account, data):
    """USER 建立自己的寵物；STAFF 為所屬收容所建立（不連結政府資料）。"""
    if account["role"] == "STAFF":
        require_active_staff(account)
        owner_id, shelter_id = None, account["shelter_id"]
    elif account["role"] == "USER":
        owner_id, shelter_id = account["account_id"], None
    else:
        raise forbidden()
    with transaction() as conn:
        _check_adult_size(_check_breed(conn, data.breed_id), data.adult_size, data.expected_adult_weight_kg)
        pet_id = pets.insert(conn, owner_id=owner_id, shelter_id=shelter_id, source_animal_id=None,
                             **data.model_dump())
        return pets.get(conn, pet_id)


def get(account, pet_id):
    with transaction() as conn:
        return _authorize(conn, account, pet_id)


def update(account, pet_id, data):
    # 未提供的欄位不改；明確送出 null 只對選填欄位有意義（清除）
    nullable = {"adult_size", "environment", "expected_adult_weight_kg"}
    fields = {k: v for k, v in data.model_dump(exclude_unset=True).items() if v is not None or k in nullable}
    with transaction() as conn:
        pet = _authorize(conn, account, pet_id, for_update=True)
        species = _check_breed(conn, fields["breed_id"]) if "breed_id" in fields else pet["species"]
        _check_adult_size(species, fields.get("adult_size", pet["adult_size"]),
                          fields.get("expected_adult_weight_kg", pet["expected_adult_weight_kg"]))
        pets.update(conn, pet_id, fields)
        return pets.get(conn, pet_id)


def delete(account, pet_id):
    """軟刪除：健康紀錄、推薦與回饋都保留。移轉進行中不可刪除。"""
    with transaction() as conn:
        _authorize(conn, account, pet_id, for_update=True)
        if pets.has_pending_transfer(conn, pet_id):
            raise conflict("TRANSFER_PENDING", "此寵物有待確認的移轉，無法刪除")
        pets.soft_delete(conn, pet_id)


def import_from_animal(account, data):
    """領養非合作收容所的動物後，把政府資料的基本資訊匯入成自己的寵物檔案。

    不先查「是否已建檔」再新增：直接 INSERT，由 pet.source_animal_id 的 UNIQUE 約束
    保證同一隻動物只會有一份檔案（兩人同時匯入時，後到者得到 409）。
    """
    if account["role"] != "USER":
        raise forbidden()
    with transaction() as conn:
        animal = animals.get(conn, data.animal_id)
        if animal is None:
            raise not_found("動物")
        species = SPECIES_BY_KIND.get(animal["kind"])
        if species is None:
            raise invalid("平台的寵物檔案目前只支援犬、貓", "SPECIES_NOT_SUPPORTED")
        if animal["partner_status"] == "APPROVED":
            raise conflict("USE_TRANSFER", "這是合作收容所的動物，請由收容所員工發起檔案移轉")

        breed_id = data.breed_id or pets.suggest_breed(conn, species, animal["variety"])
        if breed_id is None or _check_breed(conn, breed_id) != species:
            raise invalid("品種與動物的物種不符", "BREED_SPECIES_MISMATCH")

        # 政府資料只有「幼年／成年」，沒給出生日期時用粗估值並標記為估計
        birth_date = data.birth_date or dt.date.today() - dt.timedelta(
            days=180 if animal["age"] == "CHILD" else 365 * 3)
        pet_id = pets.insert(
            conn, breed_id=breed_id, owner_id=account["account_id"], shelter_id=None,
            source_animal_id=animal["animal_id"],
            pet_name=data.pet_name or (animal["variety"] or animal["kind"])[:30],
            sex=animal["sex"], birth_date=birth_date, birth_estimated=data.birth_date is None,
            neutered=animal["sterilization"], activity_level=data.activity_level,
            adult_size=_default_size(species, data.adult_size, animal["bodytype"], data.expected_adult_weight_kg),
            environment=data.environment, expected_adult_weight_kg=data.expected_adult_weight_kg,
        )
        demo_pause(f"建檔政府資料動物 {animal['animal_id']}")
        return pets.get(conn, pet_id)


def _default_size(species, given, bodytype, expected_kg=None):
    _check_adult_size(species, given, expected_kg)
    if given or species != "DOG":
        return given
    # 有填預期成年體重時以體重推得體型，否則用政府資料的體型
    return rules.size_of_weight(expected_kg) if expected_kg is not None else SIZE_BY_BODYTYPE.get(bodytype)


def create_from_shelter_animal(account, data):
    """Staff 為所屬收容所的政府資料動物建立平台寵物檔案（之後可記錄健康、取得推薦、送養移轉）。"""
    require_active_staff(account)
    with transaction() as conn:
        animal = animals.get(conn, data.animal_id)
        if animal is None or animal["shelter_id"] != account["shelter_id"]:
            raise not_found("動物")
        species = SPECIES_BY_KIND.get(animal["kind"])
        if species is None:
            raise invalid("平台的寵物檔案目前只支援犬、貓", "SPECIES_NOT_SUPPORTED")
        breed_id = data.breed_id or pets.suggest_breed(conn, species, animal["variety"])
        if breed_id is None or _check_breed(conn, breed_id) != species:
            raise invalid("品種與動物的物種不符", "BREED_SPECIES_MISMATCH")
        birth_date = data.birth_date or dt.date.today() - dt.timedelta(
            days=180 if animal["age"] == "CHILD" else 365 * 3)
        pet_id = pets.insert(
            conn, breed_id=breed_id, owner_id=None, shelter_id=account["shelter_id"],
            source_animal_id=animal["animal_id"],
            pet_name=data.pet_name or animal["animal_subid"][:30],
            sex=animal["sex"], birth_date=birth_date, birth_estimated=data.birth_date is None,
            neutered=animal["sterilization"], activity_level=data.activity_level,
            adult_size=_default_size(species, data.adult_size, animal["bodytype"], data.expected_adult_weight_kg),
            environment=data.environment, expected_adult_weight_kg=data.expected_adult_weight_kg,
        )
        demo_pause(f"建檔政府資料動物 {animal['animal_id']}")
        return pets.get(conn, pet_id)


# ---------------------------------------------------------------- 體重與觀察

def add_record(account, pet_id, data):
    with transaction() as conn:
        _authorize(conn, account, pet_id)
        return pets.insert_record(conn, pet_id, account["account_id"],
                                  **{**data.model_dump(), "note": (data.note or "").strip() or None})


def list_records(account, pet_id, date_from=None, date_to=None):
    with transaction() as conn:
        _authorize(conn, account, pet_id)
        return pets.list_records(conn, pet_id, date_from=date_from, date_to=date_to)


# ---------------------------------------------------------------- 健康狀況

def list_conditions(account, pet_id):
    with transaction() as conn:
        _authorize(conn, account, pet_id)
        return pets.list_conditions(conn, pet_id)


def add_condition(account, pet_id, data):
    with transaction() as conn:
        _authorize(conn, account, pet_id)
        if not pets.condition_exists(conn, data.condition_id):
            raise invalid("找不到所選的狀況", "CONDITION_NOT_FOUND")
        pets.upsert_condition(conn, pet_id, data.condition_id, since_date=data.since_date, note=data.note)
        return pets.list_conditions(conn, pet_id)


def update_condition(account, pet_id, condition_id, data):
    with transaction() as conn:
        _authorize(conn, account, pet_id)
        if pets.update_condition(conn, pet_id, condition_id, status=data.status, note=data.note) == 0:
            raise not_found("這項狀況紀錄")
        return pets.list_conditions(conn, pet_id)


# ---------------------------------------------------------------- 飲食歷程

def list_diets(account, pet_id):
    with transaction() as conn:
        _authorize(conn, account, pet_id)
        return pets.list_diets(conn, pet_id)


def add_diet(account, pet_id, data):
    with transaction() as conn:
        pet = _authorize(conn, account, pet_id)
        if data.product_id is not None:
            species = pets.product_species(conn, data.product_id)
            if species is None:
                raise invalid("找不到所選的產品", "PRODUCT_NOT_FOUND")
            if species != pet["species"]:
                raise invalid("這項產品不適用於此物種", "PRODUCT_SPECIES_MISMATCH")
        pets.insert_diet(conn, pet_id, account["account_id"], **data.model_dump())
        return pets.list_diets(conn, pet_id)


def update_diet(account, pet_id, diet_id, data):
    fields = data.model_dump(exclude_unset=True)
    with transaction() as conn:
        _authorize(conn, account, pet_id)
        # end_date 早於 start_date 由 ck_diet_dates 擋下（轉成 422）
        if pets.update_diet(conn, pet_id, diet_id, fields) == 0:
            raise not_found("這筆飲食紀錄")
        return pets.list_diets(conn, pet_id)


# ---------------------------------------------------------------- 回饋

def list_feedback(account, pet_id):
    with transaction() as conn:
        _authorize(conn, account, pet_id)
        return pets.list_feedback(conn, pet_id)


def add_feedback(account, pet_id, data):
    """只能對這隻寵物實際吃過（有飲食紀錄）的平台產品給回饋。"""
    with transaction() as conn:
        _authorize(conn, account, pet_id)
        if not pets.has_eaten(conn, pet_id, data.product_id):
            raise invalid("請先在飲食歷程記錄這項產品，再提供回饋", "NOT_EATEN")
        pets.insert_feedback(conn, pet_id, product_id=data.product_id, acceptance=data.acceptance,
                             comment=(data.comment or "").strip() or None)
        return pets.list_feedback(conn, pet_id)


def update_feedback(account, feedback_id, data):
    with transaction() as conn:
        row = pets.get_feedback(conn, feedback_id)
        if row is None:
            raise not_found("回饋")
        _authorize(conn, account, row["pet_id"])
        pets.update_feedback(conn, feedback_id, acceptance=data.acceptance, comment=data.comment)
        return pets.list_feedback(conn, row["pet_id"])
