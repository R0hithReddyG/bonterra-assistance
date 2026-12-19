-- Synthetic data. Staff ids are the fixture identities selected with COMMUNITY_BRIDGE_USER.
INSERT INTO nonprofits (id, name) VALUES
  ('harbor', 'Harbor Light Community'),
  ('river', 'Riverside Neighbors');

INSERT INTO staff (id, nonprofit_id, name, role) VALUES
  ('harbor-caseworker', 'harbor', 'Casey Morgan', 'case_worker'),
  ('harbor-manager', 'harbor', 'Priya Nair', 'program_manager'),
  ('harbor-finance', 'harbor', 'Finley Brooks', 'finance'),
  ('river-caseworker', 'river', 'Riley Stone', 'case_worker'),
  ('river-manager', 'river', 'Marcus Reed', 'program_manager'),
  ('river-finance', 'river', 'Rowan Ellis', 'finance');

INSERT INTO participants (id, nonprofit_id, name) VALUES
  ('part-harbor-1', 'harbor', 'Ana Torres'),
  ('part-harbor-2', 'harbor', 'Ben Okafor'),
  ('part-river-1', 'river', 'Cara Lindqvist'),
  ('part-river-2', 'river', 'Dev Patel');

INSERT INTO funds (id, nonprofit_id, name, allocation_cents) VALUES
  ('fund-harbor-rent', 'harbor', 'Rent Relief 2026', 1000000),
  ('fund-harbor-transit', 'harbor', 'Transportation Pilot', 50000),
  ('fund-river-general', 'river', 'General Assistance 2026', 500000),
  ('fund-river-utility', 'river', 'Utility Help 2026', 100000);
