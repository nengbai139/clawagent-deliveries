CREATE TABLE demo_metric (id int);
INSERT INTO demo_metric SELECT generate_series(1, 1000);
DELETE FROM demo_metric WHERE id <= 400;
