"""公開的目錄查詢：飼料產品與待領養動物。"""
from ..db import transaction
from ..errors import not_found
from ..repositories import animals, products


def search_products(page, **filters):
    with transaction() as conn:
        return products.search(conn, limit=page.limit, offset=page.offset, **filters)


def get_product(product_id, *, include_discontinued=False):
    """產品詳情：主檔加上包裝、成分、適用需求、適用品種與餵食指南。"""
    with transaction() as conn:
        product = products.get(conn, product_id)
        if product is None or (product["status"] != "ON_SALE" and not include_discontinued):
            raise not_found("產品")
        product["packages"] = products.list_packages(conn, product_id)
        product["ingredients"] = products.list_ingredients(conn, product_id)
        product["conditions"] = products.list_conditions(conn, product_id)
        product["breeds"] = products.list_breeds(conn, product_id)
        product["feeding_guide"] = products.list_feeding_guide(conn, product_id)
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
