CREATE TABLE IF NOT EXISTS players (
    guild INTEGER NOT NULL, user INTEGER NOT NULL, data TEXT NOT NULL,
    PRIMARY KEY (guild, user)
);
CREATE TABLE IF NOT EXISTS skills (
    guild INTEGER NOT NULL, user INTEGER NOT NULL, skill INTEGER NOT NULL,
    PRIMARY KEY (guild, user, skill)
);
CREATE INDEX IF NOT EXISTS owners ON skills(guild, skill);
CREATE TABLE IF NOT EXISTS limits (
    guild INTEGER NOT NULL, skill INTEGER NOT NULL, maximum INTEGER NOT NULL,
    PRIMARY KEY (guild, skill)
);
CREATE TABLE IF NOT EXISTS panels (
    guild INTEGER NOT NULL, kind TEXT NOT NULL, owner INTEGER NOT NULL,
    message INTEGER NOT NULL, state TEXT NOT NULL,
    PRIMARY KEY (guild, kind, owner), UNIQUE(message)
);
