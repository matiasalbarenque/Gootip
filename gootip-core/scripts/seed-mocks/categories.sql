-- From gootip-core, run this against the migrated local database:
-- psql -h 127.0.0.1 -p 5433 -U core_runtime -d gootip -v ON_ERROR_STOP=1 -f scripts/seed-mocks/categories.sql

BEGIN;

INSERT INTO core.categories (name, description)
VALUES
  ('Baby Care', NULL),
  ('Bakery', 'Bread, rolls, pastries, and other baked goods.'),
  ('Beverages', 'Juices, soft drinks, coffee, tea, and bottled water.'),
  ('Breakfast Foods', NULL),
  ('Canned Goods', 'Shelf-stable vegetables, soups, and beans.'),
  ('Cleaning Supplies', NULL),
  ('Condiments and Sauces', 'Dressings, spreads, marinades, and cooking sauces.'),
  ('Dairy and Eggs', 'Milk, cheese, yogurt, butter, and eggs.'),
  ('Deli', NULL),
  ('Frozen Foods', 'Frozen meals, vegetables, and desserts.'),
  ('Fruit', NULL),
  ('Grains and Pasta', 'Rice, noodles, couscous, and other grains.'),
  ('Health and Wellness', NULL),
  ('Home and Kitchen', NULL),
  ('International Foods', 'Ingredients and pantry staples from around the world.'),
  ('Meat and Poultry', NULL),
  ('Pantry', 'Everyday cooking staples such as flour, sugar, and oil.'),
  ('Paper Products', NULL),
  ('Personal Care', NULL),
  ('Pet Supplies', 'Pet food, treats, and everyday supplies.'),
  ('Plant-Based Foods', NULL),
  ('Seafood', NULL),
  ('Snacks', 'Crackers, chips, nuts, and other ready-to-eat snacks.'),
  ('Spices and Seasonings', NULL),
  ('Vegetables', NULL)
ON CONFLICT (lower(name)) DO NOTHING;

COMMIT;
