-- DuckDB. Export only English-language foods sold by weight, with per-100 g fields.
COPY (SELECT code, list_filter(product_name,lambda x: x.lang='en')[1].text AS name, brands AS brand, 
list_filter(nutriments,lambda x: x.name='energy-kcal')[1]."100g" AS kcal,
list_filter(nutriments,lambda x: x.name='proteins')[1]."100g" AS protein,
list_filter(nutriments,lambda x: x.name='carbohydrates')[1]."100g" AS carb,
list_filter(nutriments,lambda x: x.name='fat')[1]."100g" AS fat
FROM 'https://huggingface.co/datasets/openfoodfacts/product-database/resolve/main/food.parquet' WHERE list_has_any(countries_tags, ['en:ireland','en:united-kingdom'])
AND product_quantity_unit='g' AND list_filter(product_name,lambda x: x.lang='en')[1].text is not null 
LIMIT 95000) TO 'off.csv' (HEADER, DELIMITER ',');
