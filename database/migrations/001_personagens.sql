CREATE TABLE servidores (
    id INTEGER PRIMARY KEY CHECK(id > 0)
);
CREATE TABLE usuarios (
    id INTEGER PRIMARY KEY CHECK(id > 0)
);
CREATE TABLE personagens (
    id INTEGER PRIMARY KEY,
    servidor_id INTEGER NOT NULL REFERENCES servidores(id),
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
    cor TEXT,
    UNIQUE (servidor_id, usuario_id),
    UNIQUE (servidor_id, id)
);
CREATE INDEX personagens_usuario ON personagens(usuario_id);
CREATE TABLE atributos (
    personagem_id INTEGER PRIMARY KEY REFERENCES personagens(id) ON DELETE CASCADE,
    vida INTEGER NOT NULL DEFAULT 0 CHECK (vida >= 0),
    velocidade INTEGER NOT NULL DEFAULT 0 CHECK (velocidade >= 0),
    folego INTEGER NOT NULL DEFAULT 0 CHECK (folego >= 0),
    energia INTEGER NOT NULL DEFAULT 0 CHECK (energia >= 0),
    pontos INTEGER NOT NULL DEFAULT 0 CHECK (pontos >= 0),
    pontos_semanais INTEGER NOT NULL DEFAULT 0 CHECK (pontos_semanais >= 0),
    kills INTEGER NOT NULL DEFAULT 0 CHECK (kills >= 0),
    sangue INTEGER NOT NULL DEFAULT 0 CHECK (sangue >= 0)
) STRICT;
CREATE INDEX atributos_ranking ON atributos(pontos DESC) WHERE pontos > 0;
CREATE TABLE aparencias (
    personagem_id INTEGER NOT NULL REFERENCES personagens(id) ON DELETE CASCADE,
    classe TEXT NOT NULL CHECK (classe IN ('Apa','ApaHib','ApaOni','ApaMu')),
    url TEXT NOT NULL,
    PRIMARY KEY (personagem_id, classe)
);
CREATE TABLE ultimos_rolls (
    personagem_id INTEGER PRIMARY KEY REFERENCES personagens(id) ON DELETE CASCADE,
    titulo TEXT NOT NULL,
    descricao TEXT NOT NULL,
    imagem TEXT,
    cor TEXT,
    rodape TEXT,
    peso INTEGER CHECK (peso > 0)
);

CREATE TABLE habilidades (
    id INTEGER PRIMARY KEY,
    nome TEXT NOT NULL UNIQUE,
    categoria TEXT NOT NULL,
    extra INTEGER NOT NULL CHECK (extra IN (0,1)),
    limite_padrao INTEGER NOT NULL CHECK (limite_padrao >= 0)
);
CREATE TABLE personagem_habilidades (
    personagem_id INTEGER NOT NULL REFERENCES personagens(id) ON DELETE CASCADE,
    habilidade_id INTEGER NOT NULL REFERENCES habilidades(id),
    adquirido_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (personagem_id, habilidade_id)
);
CREATE INDEX titulares_habilidade ON personagem_habilidades(habilidade_id, personagem_id);
CREATE TABLE limites_habilidades (
    servidor_id INTEGER NOT NULL REFERENCES servidores(id),
    habilidade_id INTEGER NOT NULL REFERENCES habilidades(id),
    maximo INTEGER NOT NULL CHECK (maximo >= 0),
    PRIMARY KEY (servidor_id, habilidade_id)
) STRICT;

CREATE TABLE itens (
    codigo TEXT PRIMARY KEY,
    nome TEXT NOT NULL,
    categoria TEXT NOT NULL,
    doavel INTEGER NOT NULL CHECK (doavel IN (0,1)),
    inicial INTEGER NOT NULL CHECK (inicial >= 0)
) STRICT;
CREATE TABLE inventarios (
    personagem_id INTEGER NOT NULL REFERENCES personagens(id) ON DELETE CASCADE,
    item_id TEXT NOT NULL REFERENCES itens(codigo),
    quantidade INTEGER NOT NULL CHECK (quantidade >= 0),
    PRIMARY KEY (personagem_id, item_id)
) STRICT;
CREATE INDEX inventarios_item ON inventarios(item_id, personagem_id);
