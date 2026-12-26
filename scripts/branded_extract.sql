-- DuckDB. Extract the food, branded_food and food_nutrient CSVs from the FDC branded ZIP.
COPY (
 WITH products AS (
    SELECT f.fdc_id, f.description AS name, coalesce(b.brand_name, b.brand_owner) AS brand
    FROM read_csv('food.csv', all_varchar=true) f
    JOIN read_csv('branded_food.csv', all_varchar=true) b USING (fdc_id)
    WHERE lower(b.serving_size_unit) = 'g' AND b.discontinued_date IS NULL
    ORDER BY f.fdc_id LIMIT 55000
 ), macros AS (
    SELECT n.fdc_id, max(n.amount) FILTER (WHERE nutrient_id='1008') AS kcal,
           max(n.amount) FILTER (WHERE nutrient_id='1003') AS protein,
           max(n.amount) FILTER (WHERE nutrient_id='1005') AS carb,
           max(n.amount) FILTER (WHERE nutrient_id='1004') AS fat
    FROM read_csv('food_nutrient.csv', all_varchar=true) n
    JOIN products USING (fdc_id)
    WHERE nutrient_id IN ('1008','1003','1005','1004')
    GROUP BY n.fdc_id
 )
 SELECT fdc_id AS code, name, brand, kcal, protein, carb, fat
 FROM products JOIN macros USING (fdc_id)
 WHERE kcal IS NOT NULL AND protein IS NOT NULL AND carb IS NOT NULL AND fat IS NOT NULL
 ORDER BY fdc_id LIMIT 36000
) TO 'branded.csv' (HEADER, DELIMITER ',');
