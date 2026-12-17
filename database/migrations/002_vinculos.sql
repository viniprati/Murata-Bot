CREATE TABLE respiracoes (
    id TEXT PRIMARY KEY NOT NULL,
    cargo_id INTEGER NOT NULL UNIQUE
);
CREATE TABLE kekkijutsus (
    id TEXT PRIMARY KEY NOT NULL,
    cargo_id INTEGER NOT NULL UNIQUE
);
CREATE TABLE familias (
    id TEXT PRIMARY KEY NOT NULL,
    nome TEXT NOT NULL UNIQUE
);
CREATE TABLE vips (
    id TEXT PRIMARY KEY NOT NULL,
    cargo_id INTEGER NOT NULL UNIQUE
);
CREATE TABLE personagem_respiracoes (
    personagem_id INTEGER NOT NULL REFERENCES personagens(id) ON DELETE CASCADE,
    respiracao_id TEXT NOT NULL REFERENCES respiracoes(id),
    PRIMARY KEY (personagem_id, respiracao_id)
);
CREATE TABLE personagem_kekkijutsus (
    personagem_id INTEGER NOT NULL REFERENCES personagens(id) ON DELETE CASCADE,
    kekkijutsu_id TEXT NOT NULL REFERENCES kekkijutsus(id),
    PRIMARY KEY (personagem_id, kekkijutsu_id)
);
CREATE TABLE personagem_familias (
    personagem_id INTEGER NOT NULL REFERENCES personagens(id) ON DELETE CASCADE,
    familia_id TEXT NOT NULL REFERENCES familias(id),
    PRIMARY KEY (personagem_id, familia_id)
);
CREATE TABLE personagem_vips (
    personagem_id INTEGER NOT NULL REFERENCES personagens(id) ON DELETE CASCADE,
    vip_id TEXT NOT NULL REFERENCES vips(id),
    PRIMARY KEY (personagem_id, vip_id)
);
CREATE INDEX titulares_respiracao ON personagem_respiracoes(respiracao_id, personagem_id);
CREATE INDEX titulares_kekkijutsu ON personagem_kekkijutsus(kekkijutsu_id, personagem_id);
CREATE INDEX titulares_familia ON personagem_familias(familia_id, personagem_id);
CREATE INDEX titulares_vip ON personagem_vips(vip_id, personagem_id);

CREATE TABLE formas (
    comando TEXT PRIMARY KEY NOT NULL,
    respiracao_id TEXT NOT NULL REFERENCES respiracoes(id),
    numero INTEGER NOT NULL CHECK (numero > 0),
    UNIQUE(respiracao_id, numero)
);
CREATE TABLE tecnicas (
    comando TEXT PRIMARY KEY NOT NULL,
    kekkijutsu_id TEXT NOT NULL REFERENCES kekkijutsus(id),
    numero INTEGER NOT NULL CHECK (numero > 0),
    UNIQUE(kekkijutsu_id, numero)
);
CREATE TABLE golpes_luta (
    comando TEXT PRIMARY KEY,
    dano INTEGER NOT NULL CHECK (dano >= 0),
    custo INTEGER NOT NULL CHECK (custo >= 0),
    recurso TEXT NOT NULL CHECK (recurso IN ('ambos','Energia','Fôlego')),
    usos INTEGER CHECK (usos > 0),
    recarga INTEGER CHECK (recarga >= 0),
    indefensavel INTEGER NOT NULL CHECK (indefensavel IN (0,1)),
    inevitavel INTEGER NOT NULL CHECK (inevitavel IN (0,1))
) STRICT;
