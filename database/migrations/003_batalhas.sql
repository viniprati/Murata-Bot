CREATE TABLE batalhas (
    id INTEGER PRIMARY KEY,
    servidor_id INTEGER NOT NULL REFERENCES servidores(id),
    tipo TEXT NOT NULL CHECK (tipo IN ('luta','pvp')),
    dono_id INTEGER NOT NULL,
    mensagem_id INTEGER NOT NULL UNIQUE,
    turno INTEGER NOT NULL CHECK(turno > 0),
    revisao INTEGER NOT NULL CHECK(revisao >= 0),
    limite_turnos INTEGER CHECK(limite_turnos >= 0),
    UNIQUE (servidor_id, tipo, dono_id),
    UNIQUE (servidor_id, id)
) STRICT;

CREATE TABLE missoes (
    batalha_id INTEGER PRIMARY KEY REFERENCES batalhas(id) ON DELETE CASCADE,
    inimigo TEXT NOT NULL,
    vida_inimigo INTEGER NOT NULL CHECK(vida_inimigo >= 0),
    ataque INTEGER NOT NULL,
    recurso TEXT NOT NULL,
    saldo INTEGER NOT NULL CHECK(saldo BETWEEN 0 AND capacidade),
    capacidade INTEGER NOT NULL,
    recuperacao INTEGER NOT NULL,
    forca INTEGER NOT NULL,
    relato TEXT NOT NULL
) STRICT;

-- O dono identifica o jogador na missão ou o canal no PVP.
-- Um participante é um personagem do mesmo servidor ou um NPC local.
CREATE TABLE participantes_batalha (
    servidor_id INTEGER NOT NULL,
    batalha_id INTEGER NOT NULL,
    posicao INTEGER NOT NULL CHECK (posicao BETWEEN 1 AND 6),
    personagem_id INTEGER,
    npc TEXT,
    vida INTEGER NOT NULL CHECK (vida BETWEEN 0 AND vida_maxima),
    vida_maxima INTEGER NOT NULL CHECK (vida_maxima > 0),
    PRIMARY KEY (batalha_id, posicao),
    UNIQUE (batalha_id, personagem_id),
    CHECK ((personagem_id IS NULL) <> (npc IS NULL)),
    FOREIGN KEY (servidor_id, batalha_id) REFERENCES batalhas(servidor_id,id) ON DELETE CASCADE,
    FOREIGN KEY (servidor_id, personagem_id) REFERENCES personagens(servidor_id,id)
) STRICT;
CREATE INDEX batalhas_personagem ON participantes_batalha(personagem_id, batalha_id);
CREATE TABLE usos_batalha (
    batalha_id INTEGER NOT NULL,
    posicao INTEGER NOT NULL,
    nome TEXT NOT NULL,
    usados INTEGER NOT NULL CHECK(usados >= 0),
    maximo INTEGER NOT NULL DEFAULT 0 CHECK(maximo = 0 OR usados <= maximo),
    recarga INTEGER NOT NULL DEFAULT 0 CHECK(recarga >= 0),
    ativo INTEGER NOT NULL DEFAULT 0 CHECK(ativo >= 0),
    disponivel_em INTEGER CHECK(disponivel_em >= 0),
    PRIMARY KEY (batalha_id, posicao, nome),
    FOREIGN KEY (batalha_id, posicao) REFERENCES participantes_batalha(batalha_id, posicao) ON DELETE CASCADE
) STRICT;
