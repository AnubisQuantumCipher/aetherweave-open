CREATE TABLE owner_incarnations (
 owner TEXT PRIMARY KEY,
 epoch TEXT NOT NULL CHECK(length(epoch)=32 AND epoch NOT GLOB '*[^0-9a-f]*')
);
--> statement-breakpoint
INSERT INTO owner_incarnations(owner,epoch)
SELECT owner,lower(hex(randomblob(16))) FROM (SELECT owner FROM players UNION SELECT owner FROM jobs);
