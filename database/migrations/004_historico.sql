CREATE TABLE transacoes (
    id INTEGER PRIMARY KEY,
    servidor_id INTEGER NOT NULL REFERENCES servidores(id),
    origem_id INTEGER,
    destino_id INTEGER,
    item_id TEXT NOT NULL REFERENCES itens(codigo),
    quantidade INTEGER NOT NULL CHECK(quantidade > 0),
    tipo TEXT NOT NULL,
    autor_id INTEGER REFERENCES usuarios(id),
    criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (servidor_id, origem_id) REFERENCES personagens(servidor_id, id),
    FOREIGN KEY (servidor_id, destino_id) REFERENCES personagens(servidor_id, id),
    CHECK (origem_id IS NOT destino_id)
) STRICT;
CREATE INDEX transacoes_origem ON transacoes(servidor_id, origem_id, id DESC);
CREATE INDEX transacoes_destino ON transacoes(servidor_id, destino_id, id DESC);
CREATE TABLE logs_administrativos (
    id INTEGER PRIMARY KEY,
    servidor_id INTEGER NOT NULL REFERENCES servidores(id),
    administrador_id INTEGER NOT NULL REFERENCES usuarios(id),
    personagem_id INTEGER,
    comando TEXT NOT NULL,
    campo TEXT NOT NULL,
    anterior TEXT,
    novo TEXT,
    criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (servidor_id, personagem_id) REFERENCES personagens(servidor_id,id)
);
CREATE INDEX logs_personagem ON logs_administrativos(servidor_id, personagem_id, id DESC);
CREATE INDEX logs_autor ON logs_administrativos(servidor_id, administrador_id, id DESC);
