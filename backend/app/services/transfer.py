"""領養移轉：合作收容所把寵物檔案的管理權交給領養人。

併行控制（報告與現場展示的重點）：
  * 發起：同一隻寵物同時最多一筆 PENDING，由部分唯一索引 uq_transfer_one_pending 保證。
    兩位員工同時送出時，資料庫只接受一筆，另一筆得到 409。
  * 接受 / 拒絕 / 取消：都先以 SELECT ... FOR UPDATE 鎖住移轉列，再檢查狀態是否仍為
    PENDING。領養人按「接受」與員工按「取消」同時發生時，後取得鎖的一方會看到狀態
    已改變而得到 409，不會出現「已取消卻又換了主人」的結果。
  * 接受時，在同一個交易內更新移轉狀態與寵物的擁有者；任何一步失敗都整個回復。
  * 上鎖順序固定為 移轉 → 寵物，避免死鎖。
"""
from ..db import demo_pause, transaction
from ..deps import require_active_staff
from ..errors import conflict, forbidden, invalid, not_found
from ..repositories import pets, transfers

ALREADY_HANDLED = ("TRANSFER_NOT_PENDING", "此移轉已被處理（已接受、拒絕或取消）")


def create(account, pet_id, adopter_email):
    require_active_staff(account)
    with transaction() as conn:
        pet = pets.get_for_update(conn, pet_id)
        # 寵物不存在、已刪除、或不在本收容所（包含已送養給飼主）一律回 404
        if pet is None or pet["status"] != "ACTIVE" or pet["shelter_id"] != account["shelter_id"]:
            raise not_found("寵物")
        adopter = transfers.find_adopter(conn, adopter_email.strip().lower())
        if adopter is None or adopter["role"] != "USER" or adopter["status"] != "ACTIVE":
            raise invalid("找不到這個電子信箱的飼主帳號，請確認領養人已註冊", "ADOPTER_NOT_FOUND")
        transfer_id = transfers.insert(conn, pet_id=pet_id, shelter_id=account["shelter_id"],
                                       staff_id=account["account_id"], adopter_id=adopter["account_id"])
        demo_pause(f"發起移轉（寵物 {pet_id}）")
        return transfers.get(conn, transfer_id)


def _lock_pending(conn, transfer_id):
    row = transfers.lock(conn, transfer_id)
    if row is None:
        raise not_found("移轉")
    return row


def accept(account, transfer_id):
    if account["role"] != "USER":
        raise forbidden()
    with transaction() as conn:
        row = _lock_pending(conn, transfer_id)
        if row["adopter_id"] != account["account_id"]:
            raise not_found("移轉")
        if row["status"] != "PENDING":
            raise conflict(*ALREADY_HANDLED)
        pet = pets.get_for_update(conn, row["pet_id"])
        # 防禦性檢查：寵物必須仍在發起移轉的收容所
        if pet["shelter_id"] != row["shelter_id"] or pet["status"] != "ACTIVE":
            raise conflict("PET_UNAVAILABLE", "這隻寵物目前無法移轉")
        transfers.set_status(conn, transfer_id, "ACCEPTED")
        transfers.hand_over_pet(conn, row["pet_id"], account["account_id"])
        demo_pause(f"接受移轉 {transfer_id}")
        return transfers.get(conn, transfer_id)


def reject(account, transfer_id):
    if account["role"] != "USER":
        raise forbidden()
    with transaction() as conn:
        row = _lock_pending(conn, transfer_id)
        if row["adopter_id"] != account["account_id"]:
            raise not_found("移轉")
        if row["status"] != "PENDING":
            raise conflict(*ALREADY_HANDLED)
        transfers.set_status(conn, transfer_id, "REJECTED")
        demo_pause(f"拒絕移轉 {transfer_id}")
        return transfers.get(conn, transfer_id)


def cancel(account, transfer_id):
    require_active_staff(account)
    with transaction() as conn:
        row = _lock_pending(conn, transfer_id)
        # 以移轉當下記錄的收容所為準（員工可能調職）
        if row["shelter_id"] != account["shelter_id"]:
            raise not_found("移轉")
        if row["status"] != "PENDING":
            raise conflict(*ALREADY_HANDLED)
        transfers.set_status(conn, transfer_id, "CANCELLED")
        demo_pause(f"取消移轉 {transfer_id}")
        return transfers.get(conn, transfer_id)


def list_incoming(account):
    if account["role"] != "USER":
        raise forbidden()
    with transaction() as conn:
        return transfers.list_incoming(conn, account["account_id"])


def list_for_shelter(account, page, status=None):
    require_active_staff(account)
    with transaction() as conn:
        items = transfers.list_by_shelter(conn, account["shelter_id"], limit=page.limit,
                                          offset=page.offset, status=status)
        return items, transfers.count_by_shelter(conn, account["shelter_id"], status)
