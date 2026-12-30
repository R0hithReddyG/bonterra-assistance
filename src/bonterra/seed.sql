-- Synthetic data. OR IGNORE lets an upgrade run this over existing records.
-- Staff ids are the fixture identities selected with COMMUNITY_BRIDGE_USER.
INSERT OR IGNORE INTO nonprofits (id, name) VALUES
  ('harbor', 'Harbor Light Community'),
  ('river', 'Riverside Neighbors');

INSERT OR IGNORE INTO staff (id, nonprofit_id, name, role) VALUES
  ('harbor-caseworker', 'harbor', 'Casey Morgan', 'case_worker'),
  ('harbor-manager', 'harbor', 'Priya Nair', 'program_manager'),
  ('harbor-finance', 'harbor', 'Finley Brooks', 'finance'),
  ('river-caseworker', 'river', 'Riley Stone', 'case_worker'),
  ('river-manager', 'river', 'Marcus Reed', 'program_manager'),
  ('river-finance', 'river', 'Rowan Ellis', 'finance');

INSERT OR IGNORE INTO participants (id, nonprofit_id, name) VALUES
  ('part-harbor-1', 'harbor', 'Ana Torres'),
  ('part-harbor-2', 'harbor', 'Ben Okafor'),
  ('part-river-1', 'river', 'Cara Lindqvist'),
  ('part-river-2', 'river', 'Dev Patel');

INSERT OR IGNORE INTO funds (id, nonprofit_id, name, allocation_cents) VALUES
  ('fund-harbor-rent', 'harbor', 'Rent Relief 2026', 1000000),
  ('fund-harbor-transit', 'harbor', 'Transportation Pilot', 50000),
  ('fund-river-general', 'river', 'General Assistance 2026', 500000),
  ('fund-river-utility', 'river', 'Utility Help 2026', 100000);

-- Demonstration only: every password is community-demo.
INSERT OR IGNORE INTO logins (staff_id, password_hash) VALUES
  ('harbor-caseworker', 'b7966b73d5eb943585ef411cb1354b60$f36249b447b11e49cfaed52875b3e0131931a37264a5793a566087e02b89074aaddc1acefa96be3cf88676900a22999417b65e3c112abd37e30ede8ebca787c6'),
  ('harbor-manager', '8626e6501316f886ebf24d3a391214a4$9f698730810a701d452a56e71081eb560fdbce87ed10e3be5bfd4261272e7a839fa5fe75813931b0a845c659805987e642a9f5b67f4d4a4a46f9adedc57792c7'),
  ('harbor-finance', '5c4bf3e0c3cb081c38b98cd822542f21$c51cf6452e35e67dfdf4e0d4c59c8048617a6641f0bd40e0c9c78585dc57bfb1c32bb235f06b581859d932f2392da23dcf030d1485d7a1d3d940318467f99487'),
  ('river-caseworker', '7214f3306017b68ea73633f2d9f7c2b9$0429272e624fa224bb0870e4d3b3736a03e084a27dc77aa73fae17659693fbcbd7edcd2780de6d90e423ddb4f42cad108440a49c6b6786956c45426de2912338'),
  ('river-manager', '71088c2720eae8009182b91271217f2b$ebebd90eeb38cc9a562a383004fe0e37cfa6fcef8fbec14b756743ac97ceb4044ebbc0c0ff9b34e29d6773b13ed852b4c63947b4106d055c63f6966d70c77465'),
  ('river-finance', 'b662cd61b66fc8968e8edafc8adf522f$0ebef7ba2afa3014a4c7815ba836ff42ebf593a9b7929d4e207e40c2d3848b7f26d17d0284a823708e1eb8fce39b911e9cc662e3123caff129e1140b1403cfa6');
