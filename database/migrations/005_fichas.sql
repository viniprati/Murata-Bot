CREATE TABLE perfis (
    personagem_id INTEGER PRIMARY KEY REFERENCES personagens(id) ON DELETE CASCADE,
    nome TEXT NOT NULL CHECK(length(trim(nome)) BETWEEN 1 AND 80),
    idade TEXT NOT NULL,
    genero TEXT NOT NULL,
    historia TEXT NOT NULL,
    imagem TEXT NOT NULL,
    revisao INTEGER NOT NULL DEFAULT 1
) STRICT;

CREATE TABLE personagem_equipamentos (
    personagem_id INTEGER NOT NULL REFERENCES personagens(id) ON DELETE CASCADE,
    item TEXT NOT NULL,
    origem TEXT NOT NULL CHECK(origem IN ('cargo','permanente','manual')),
    equipado INTEGER NOT NULL DEFAULT 0 CHECK(equipado IN (0,1)),
    PRIMARY KEY(personagem_id,item)
) STRICT;
CREATE UNIQUE INDEX equipamento_ativo ON personagem_equipamentos(personagem_id) WHERE equipado=1;

CREATE TABLE personagem_maestrias (
    personagem_id INTEGER NOT NULL REFERENCES personagens(id) ON DELETE CASCADE,
    escola TEXT NOT NULL,
    nivel INTEGER NOT NULL CHECK(nivel>0),
    PRIMARY KEY(personagem_id,escola)
) STRICT;

ALTER TABLE habilidades ADD COLUMN sem_limite INTEGER NOT NULL DEFAULT 0 CHECK(sem_limite IN (0,1));
UPDATE habilidades SET limite_padrao=6 WHERE (id=9 AND limite_padrao=7) OR (id=11 AND limite_padrao=4);
UPDATE habilidades SET limite_padrao=7 WHERE id=12 AND limite_padrao=8;
UPDATE habilidades SET limite_padrao=8 WHERE (id=13 AND limite_padrao=9) OR (id=14 AND limite_padrao=7);
UPDATE habilidades SET limite_padrao=3 WHERE id=26 AND limite_padrao=5;
UPDATE habilidades SET sem_limite=1, limite_padrao=0 WHERE id IN (27,29) AND limite_padrao=15;

CREATE TABLE grupos_habilidades (
    personagem_id INTEGER PRIMARY KEY REFERENCES personagens(id) ON DELETE CASCADE,
    raca TEXT,
    quebra INTEGER NOT NULL CHECK(quebra IN (0,1)),
    superior_um INTEGER NOT NULL CHECK(superior_um IN (0,1))
) STRICT;
CREATE VIEW habilidades_efetivas AS
    SELECT personagem_id, habilidade_id FROM personagem_habilidades
    UNION
    SELECT personagem_id, 11 FROM grupos_habilidades WHERE superior_um=1
    UNION
    SELECT personagem_id, 14 FROM grupos_habilidades WHERE superior_um=1;

ALTER TABLE personagens ADD COLUMN revisao_habilidades INTEGER NOT NULL DEFAULT 0;
CREATE TRIGGER habilidade_adicionada AFTER INSERT ON personagem_habilidades BEGIN
    UPDATE personagens SET revisao_habilidades=revisao_habilidades+1 WHERE id=NEW.personagem_id;
END;
CREATE TRIGGER habilidade_removida AFTER DELETE ON personagem_habilidades BEGIN
    UPDATE personagens SET revisao_habilidades=revisao_habilidades+1 WHERE id=OLD.personagem_id;
END;
