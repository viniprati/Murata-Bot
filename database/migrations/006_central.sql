-- A conta de missões pertence à ficha daquele servidor.
CREATE TABLE progresso_missoes (
    personagem_id INTEGER PRIMARY KEY REFERENCES personagens(id) ON DELETE CASCADE,
    concluidas INTEGER NOT NULL DEFAULT 0 CHECK(concluidas >= 0),
    corpos INTEGER NOT NULL DEFAULT 0 CHECK(corpos >= 0),
    tokens INTEGER NOT NULL DEFAULT 0 CHECK(tokens >= 0),
    pergaminhos INTEGER NOT NULL DEFAULT 0 CHECK(pergaminhos >= 0),
    nivel INTEGER NOT NULL DEFAULT 0 CHECK(nivel >= 0),
    dinheiro INTEGER NOT NULL DEFAULT 0 CHECK(dinheiro >= 0),
    rank_ate INTEGER NOT NULL DEFAULT 0,
    semanal_ate INTEGER NOT NULL DEFAULT 0,
    diaria_ate INTEGER NOT NULL DEFAULT 0,
    pesado_ate INTEGER NOT NULL DEFAULT 0,
    basico_ate INTEGER NOT NULL DEFAULT 0
) STRICT;

CREATE TABLE canais_missoes (
    servidor_id INTEGER NOT NULL REFERENCES servidores(id),
    chave TEXT NOT NULL,
    canal INTEGER NOT NULL,
    PRIMARY KEY (servidor_id, chave, canal)
) STRICT;

CREATE TABLE historico_missoes (
    id INTEGER PRIMARY KEY,
    personagem_id INTEGER NOT NULL REFERENCES personagens(id) ON DELETE CASCADE,
    momento INTEGER NOT NULL,
    categoria TEXT NOT NULL,
    nome TEXT NOT NULL,
    resultado TEXT NOT NULL,
    detalhe TEXT NOT NULL,
    autor_id INTEGER REFERENCES usuarios(id)
) STRICT;
CREATE INDEX historico_por_jogador ON historico_missoes(personagem_id, id DESC);

-- A expedição e seus NPCs são removidos junto do painel. O histórico permanece.
CREATE TABLE expedicoes (
    batalha_id INTEGER PRIMARY KEY REFERENCES batalhas(id) ON DELETE CASCADE,
    categoria TEXT NOT NULL CHECK(categoria IN ('rank','semanal','diaria')),
    chave TEXT NOT NULL,
    nome TEXT NOT NULL,
    canal INTEGER NOT NULL,
    oni INTEGER NOT NULL CHECK(oni IN (0,1)),
    etapa INTEGER NOT NULL CHECK(etapa >= 0),
    escola TEXT NOT NULL
) STRICT;
CREATE TABLE etapas_missao (
    batalha_id INTEGER NOT NULL REFERENCES expedicoes(batalha_id) ON DELETE CASCADE,
    ordem INTEGER NOT NULL,
    inimigo TEXT NOT NULL,
    nome TEXT NOT NULL,
    vida INTEGER NOT NULL CHECK(vida > 0),
    dano INTEGER NOT NULL CHECK(dano >= 0),
    tokens INTEGER NOT NULL CHECK(tokens >= 0),
    efeitos TEXT NOT NULL,
    PRIMARY KEY (batalha_id, ordem)
) STRICT;

CREATE TABLE treinos (
    personagem_id INTEGER PRIMARY KEY REFERENCES personagens(id) ON DELETE CASCADE,
    modalidade TEXT NOT NULL CHECK(modalidade IN ('basico','pesado','grupo')),
    canal INTEGER NOT NULL,
    inicio INTEGER NOT NULL,
    horas INTEGER NOT NULL CHECK(horas BETWEEN 1 AND 5),
    grupo INTEGER
) STRICT;
CREATE INDEX treino_grupo ON treinos(grupo);

CREATE TABLE cacas (
    id INTEGER PRIMARY KEY,
    servidor_id INTEGER NOT NULL REFERENCES servidores(id),
    canal INTEGER NOT NULL,
    tabela TEXT NOT NULL,
    primeiro INTEGER NOT NULL,
    segundo INTEGER NOT NULL,
    escolha INTEGER CHECK(escolha IN (1,2)),
    elevado INTEGER NOT NULL DEFAULT 0,
    UNIQUE (servidor_id,canal)
) STRICT;
CREATE TABLE equipe_caca (
    caca_id INTEGER NOT NULL REFERENCES cacas(id) ON DELETE CASCADE,
    personagem_id INTEGER NOT NULL UNIQUE REFERENCES personagens(id) ON DELETE CASCADE,
    posicao INTEGER NOT NULL,
    oni INTEGER NOT NULL CHECK(oni IN (0,1)),
    PRIMARY KEY (caca_id,posicao)
) STRICT;

CREATE TABLE espolios (
    personagem_id INTEGER NOT NULL REFERENCES personagens(id) ON DELETE CASCADE,
    nome TEXT NOT NULL,
    quantidade INTEGER NOT NULL CHECK(quantidade>0),
    PRIMARY KEY(personagem_id,nome)
) STRICT;
