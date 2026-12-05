"""公開的目錄查詢：飼料產品與待領養動物。"""
from ..db import transaction
from ..errors import not_found
from ..repositories import animals, products
from . import rules

# Royal Canin 要求的出處聲明（見 docs/context/royal_canin_reply.md），產品頁與推薦頁顯示
ATTRIBUTION = ("本簡報/影片所使用之產品名稱與圖片，均引用自 Royal Canin 官方網站及電商平台公開資訊，"
               "僅作為學術/競賽開發與成果展示之用途。")


def search_products(page, **filters):
    with transaction() as conn:
        return products.search(conn, limit=page.limit, offset=page.offset, **filters)


def get_product(product_id, *, include_discontinued=False):
    """產品詳情：主檔加上體型、包裝、成分、產品特色、官方搭配、適用需求、適用品種與餵食表。

    官網文字（名稱、成分原文、產品特色）一律原文顯示；產品特色先經規則表的排除規則過濾，
    被排除的整筆不回傳（SPEC §10.3）。"""
    with transaction() as conn:
        product = products.get(conn, product_id)
        if product is None or (product["status"] != "ON_SALE" and not include_discontinued):
            raise not_found("產品")
        product["sizes"] = products.list_sizes(conn, product_id)
        product["packages"] = products.list_packages(conn, product_id)
        product["ingredients"] = products.list_ingredients(conn, product_id)
        product["benefits"] = rules.filter_benefits(products.list_benefits(conn, product_id))
        product["official_pairs"] = products.list_pairs(conn, product_id)
        product["conditions"] = products.list_conditions(conn, product_id)
        product["breeds"] = products.list_breeds(conn, product_id)
        product["feeding_guide"] = products.list_feeding_guide(conn, product_id)
    product["attribution"] = ATTRIBUTION
    return product


def search_animals(page, **filters):
    with transaction() as conn:
        return animals.search(conn, limit=page.limit, offset=page.offset, **filters)


def get_animal(animal_id):
    with transaction() as conn:
        animal = animals.get(conn, animal_id)
    if animal is None:
        raise not_found("動物")
    # 平台的寵物檔案與推薦只支援犬貓
    animal["supported_species"] = {"狗": "DOG", "貓": "CAT"}.get(animal["kind"])
    return animal
