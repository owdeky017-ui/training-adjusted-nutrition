INSERT INTO users (email, password_hash) VALUES ('me@test.local', 'placeholder');
INSERT INTO profiles (user_id, weight_kg, height_cm, age, sex, activity_factor, protein_g_per_kg)
VALUES (1, 78.0, 178.0, 22, 'male', 1.55, 1.6);

INSERT INTO foods (source, source_id, name, name_norm, kcal_100g, protein_100g, carb_100g, fat_100g, serving_g, serving_label)
VALUES
 ('usda_sr', '173944',      'Chicken, breast, grilled', 'chicken breast grilled', 165, 31.0, 0.0,  3.6, 120, '1 breast'),
 ('usda_sr', '174608',      'Bread, whole wheat',       'bread whole wheat',      247, 13.0, 41.0, 3.4,  38, '1 slice'),
 ('off',     '3017620422003','Porridge oats',           'porridge oats',          375, 11.0, 60.0, 7.0,  40, '1 serving');

INSERT INTO food_aliases (alias_norm, food_id) VALUES
 ('chicken breast',  1),
 ('wholemeal bread', 2),
 ('oats',            3);

INSERT INTO food_log (user_id, logged_at, raw_text, food_id, quantity_g, kcal, protein_g, carb_g, fat_g, confidence, method)
VALUES
 (1, '2026-11-07T08:15:00', 'a bowl of porridge',         3,  40, 150,  4.4, 24.0, 2.8, 0.72, 'alias'),
 (1, '2026-11-07T13:30:00', '200g chicken breast',        1, 200, 330, 62.0,  0.0, 7.2, 0.95, 'exact'),
 (1, '2026-11-07T19:45:00', 'two slices wholemeal bread', 2,  76, 188,  9.9, 31.2, 2.6, 0.88, 'alias');

INSERT INTO exercises (source_id, name, category, level, equipment, primary_muscles, met)
VALUES ('Squat_Barbell', 'Barbell Squat', 'strength', 'intermediate', 'barbell', '["quadriceps","glutes"]', 5.0);

INSERT INTO exercise_log (user_id, performed_at, exercise_id, sets, reps, weight_kg, rpe, volume_load, trimp)
VALUES (1, '2026-11-07T18:00:00', 1, 4, 8, 80.0, 7.5, 2560.0, 62.0);
