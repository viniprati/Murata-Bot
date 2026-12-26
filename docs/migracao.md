# Migração do Murata

Para atualizar um banco SQLite de uma versão Python anterior, siga a [migração automática](banco.md#atualização-do-sqlite). O procedimento abaixo é para dados vindos do BDFD.

## Dados dos jogadores do BDFD

Os 67 arquivos de texto contêm comandos e regras do BDFD. O banco novo inicia vazio. Nenhum comando busca dados do serviço anterior. Para recuperar fichas, prepare uma cópia JSON dos valores dos jogadores no formato de [fichas.exemplo.json](fichas.exemplo.json). Esse é o formato aceito pelo importador do Murata.

1. Copie o modelo para `local/fichas.json` e substitua os IDs fictícios. Crie a pasta `local/` se necessário. Ela está no `.gitignore`.
2. Informe o `guild_id` e uma lista `members` com um `user_id` por membro. Use strings para os IDs do Discord. Campos omitidos recebem os valores iniciais. Para um saldo já gasto, informe `0` explicitamente.
3. Com o bot desligado, mantenha uma cópia do banco existente e execute a prévia na raiz do projeto.

```bash
python -m scripts.importar_fichas local/fichas.json
```

A prévia simula a atualização do esquema e a importação em uma cópia em memória do banco configurado. Se o arquivo ainda não existir, ela usa um banco temporário vazio. Para gravar as fichas novas, execute a mesma operação com `--aplicar`.

```bash
python -m scripts.importar_fichas local/fichas.json --aplicar
```

Se uma ficha já existir, houver ID repetido, campo desconhecido, limite excedido ou valor inválido, o lote inteiro é revertido. Separe os lotes por servidor. Os cargos continuam no Discord. Os saldos importados devem incluir os benefícios VIP já recebidos.

| Grupo | Campos aceitos |
| --- | --- |
| Atributos e pontuação | `Vida`, `Velocidade`, `Fôlego`, `Energia`, `Pontos`, `PontosS`, `Kills`, `Sangue` |
| Rolls | `ProdRoll`, `SentidoRoll`, `FamRoll`, `FamOniRoll`, `RespRoll`, `KekkiRoll`, `MarcaRoll`, `MarechiRoll` |
| Inventário | `Timeskip`, `HalfSkip`, `SlotFam`, `SlotRK`, `StatusExtra` |
| Habilidades | `habslimite` e `habsextra`, com IDs separados por barra vertical, como no exemplo |
| Aparência | `Cor` em hexadecimal, `Apa`, `ApaHib`, `ApaOni` e `ApaMu` com URLs diretas |

## Cargos e conteúdo

- `config.py` contém os IDs das classes, dos VIPs e dos slots. `data/cargos_status.json` contém força, reflexo, controle, regeneração e ranks. As 49 regras de teto estão em `data/progressao.json`. A regra de maior limite entre as aplicáveis vence. Uma regra com dois cargos exige ambos.
- `data/tecnicas/` tem 535 comandos em 40 categorias, incluindo 15 respirações e 15 artes demoníacas numeradas. Outras artes, NPCs e ações estão em `outros.json`. No Discord, `!tecnicas` lista as categorias e `!guia` lista os 31 guias de `data/guias.json`.
- O campo `emoji` de cada respiração em `data/guias.json` define o ícone da lista e do guia. As 15 respirações usam emojis da aplicação no formato `<:nome:ID>`. Para conferir o Trovão Negro, use `!tecnicas`, `!tecnicas trovao-negro` e `-guia trovão negro`.
- Cada arquivo de categoria tem `commands`. Uma lista `requires` na raiz se aplica a todas as técnicas do arquivo. A lista da própria técnica acrescenta requisitos. Cada regra aceita qualquer ID listado em `roles` ou em `users`. Todas as regras precisam ser satisfeitas. Para adaptar o bot a outro servidor, confira também menções a cargos e canais no texto.
- `responses` contém resultados com peso relativo em `weight`. No texto, `{autor}` vira a menção de quem usou o comando e `{opcao1}` recebe uma das opções da primeira lista em `choices`. Para editar uma técnica, localize a chave, por exemplo `agua1` em `data/tecnicas/respiracoes/agua.json`, altere o texto ou os requisitos e reinicie o bot. Para incluí-la no modo automático, configure também `data/golpes_luta.json`.
- Na inicialização, o Murata inclui os golpes novos de `data/golpes_luta.json` no SQLite. Para alterar os parâmetros de um golpe já cadastrado, atualize `golpes_luta` em uma [migração SQL](banco.md#catálogos-e-configuração) e o arquivo de carga inicial.
- `data/rolls.json` preserva as tabelas de sorteio. Os valores de `game.py` iniciam o catálogo `itens`. Cada nova ficha recebe dois rolls de Prodígio, três de Sentido, três de cada família, três de Respiração, três de Kekkijutsu, um de Marca e dois de Marechi.
- Os links de imagem e GIF do material original foram mantidos e alguns podem expirar. `!imagemstatus` guarda o link direto ou a URL do anexo. Use uma URL estável para imagens permanentes. O bot não reenvia arquivos ao ImgBB. O arquivo local `bdfd/imagem status.txt` contém uma chave antiga. Revogue ou substitua a chave no serviço antes de compartilhar qualquer cópia dos originais.

Os guias `!guia nevoa-negra` e `!guia chama-negra` mostram os cargos e a numeração das formas. Os 13 golpes aguardam descrições, custos e efeitos. Também faltam os dados de `-ataque-flexivel` e `-arma-sombra3`. Os comandos de conversa, teste e chefe citados na obtenção dos estilos continuam externos ao catálogo.

## Regras que merecem conferência

- Flexibilidade Avançada e Manipulação Corporal têm cotas por raça. Alunos contam como humanos. Híbridos sem classificação definida precisam de conferência. Espírito de Luta, Fisiologia Demoníaca, Ocultação de Presença e Olhos Arco-Íris separam onis comuns e portadores de quebra da maldição. `!hablist` mostra os totais e as cotas.
- O Superior 1 recebe Imunidade à Decapitação e Presença Ameaçadora pelo cargo. O bot aceita Presença Aterrorizante como nome alternativo da habilidade 14. Resistência a Venenos foi cadastrada como extra 31, separada de Fisiologia Venenosa.
- `data/equipamentos.json` identifica os itens associados a cargos. Itens manuais não concedem cargos. Para retirar um equipamento concedido por cargo, retire o cargo primeiro. A equipe pode usar `!removeitem` para retirar um leque ou foices que permaneceram no inventário.


- Os gatilhos que estavam fora do texto exportado foram inferidos dos nomes e dos exemplos. Os dois prefixos são aceitos. A ficha e os atalhos de inventário usam as mesmas abas públicas. Só quem abriu o painel pode trocar de aba. Os botões da ficha e dos ornamentos ficam ativos por cinco minutos.
- Os resultados de Prodígio seguem as condições do arquivo antigo. A faixa de 90 a 100 corresponde a 11 resultados de 100 para Jovem Talentoso, embora o texto antigo indique 10%. Em `familia-incomum`, as quatro respostas existentes têm o mesmo peso. Em `cacar-boss-humano`, o último resultado recebeu a posição 56, antes coberta pela faixa anterior. Os dois comandos duplicados de Tomioka foram consolidados. O botão de Enmu foi ligado ao texto de ornamento já existente.
- Em `!addroll all`, o conjunto básico exclui Marca e Marechi. Em `!setinv all`, são alterados os cinco consumíveis. Doações aceitam os seis rolls básicos, Timeskip, HalfSkip e os dois slots. Os saldos ficam separados por servidor e não podem ficar negativos.
- Cada membro tem três slots comuns. As habilidades extras seguem a classificação em `data/habilidades.json`. O uso global é calculado pelos registros atuais. `!registrarhab` consulta o cadastro e `!habmigrate` ou `!migrarhab` mostram a mesma lista de `!habusuarios`. Os limites padrão seguem o catálogo de habilidades. `!habsetup force` restaura esses limites sem apagar os vínculos.
- `!setvip` concede o cargo e os bônus uma vez por VIP. A remoção desconta os bônus até o mínimo de zero. O bot consulta os cargos atuais antes de alterar um VIP ou usar um slot. Se a troca de cargo falhar ou o Discord demorar mais de 10 segundos para confirmá-la, o banco desfaz as alterações locais. Em caso de falha de conexão, confira o cargo e o inventário antes de repetir. O Discord pode ter aplicado o cargo mesmo sem devolver a confirmação.
- `!resetar @membro` preserva imagens e habilidades, encerra a luta individual, reinicia os atributos e o inventário e soma os bônus de todos os cargos VIP presentes. O reset global zera atributos e consumíveis, restaura os seis rolls básicos, preserva Marca e Marechi, imagens e habilidades e encerra os painéis. Ele não reaplica bônus VIP. O reset global e a restauração dos limites são reservados ao dono do servidor, com confirmação explícita.

## Batalhas

No canal exclusivo da Night Vision, o [combate solo pelo chat](missoes.md#combate-pelo-chat-na-night-vision) usa comandos como `!atacar`, `!agua6` e `!golpes`. Os botões de combate solo descritos abaixo correspondem aos demais servidores.

O protótipo de `!luta` definia mais botões que as ações implementadas. O modo de missão usa os sete inimigos do arquivo original, de `oni1` a `oni6` e `oni8`. Ele exige Vida e Velocidade acima de zero e usa uma cópia da ficha. O ataque básico soma Velocidade e Força. O inimigo ataca com resultados de 1 a 6, defende com 7 ou 8 e desvia com 9 ou 10. A defesa tem sucesso a partir de 6 e o desvio a partir de 7. Em uma queda simultânea, o jogador permanece com 1K. Use **Decapitar** após a queda do inimigo.

A opção **Técnica** recebe o nome do comando e resolve 134 golpes com dano e custo definidos em milhares. O cálculo considera o bônus de força, o recurso usado, limites e recargas cadastrados. **Respirar** ou **Descansar** recupera o recurso conforme os cargos e consome uma rodada. **Habilidades** lista golpes disponíveis e atalhos de RPG. Os efeitos narrativos, estados especiais e combinações de vários golpes continuam manuais. Os comandos de texto fora da missão exibem a descrição original e não descontam atributos reais.

Quando um golpe gasta o último ponto de fôlego, o jogador desmaia. Um oni que gasta toda a energia precisa passar a próxima rodada com **Descansar**. A queda do inimigo tem prioridade para a finalização. Lesões e o nocaute fora da missão continuam no RP.

As 26 maestrias e seus 153 aprimoramentos estão em `data/maestrias.json`. O botão **Habilidades** e a execução de golpes em `!luta` usam o mesmo cálculo de `maestrias.py`. A missão aplica modificadores compatíveis com um alvo, como a redução do custo de Sol, o uso adicional de Akaza 3, a recarga de Flor 2 e os danos de Água 3 e Trovão 2. Os efeitos exclusivos do último nível dependem do cargo indicado. A equipe acompanha os demais efeitos, como sangramento, clones, sorteios, reações especiais e múltiplos alvos. O novo dano base de Gyokko 5 aguarda confirmação.

`!pvp` abre um painel por canal para registradores. `!pvp 10` avisa ao passar de dez turnos. Adicione até seis membros ou NPCs, informando vida em K. Digite `-30` para dano e `+30` para cura. Cada combatente pode acompanhar dez habilidades com usos, recarga e duração. Avançar o turno reduz as recargas e durações.

No formulário **Técnica**, `chama1`, `chama 1` e `-chamas1` usam o mesmo golpe, com a mesma recarga e o mesmo limite de usos.

O banco guarda as batalhas e identifica a mensagem ativa. Cada ação atualiza a versão do painel. Se dois jogadores clicarem ao mesmo tempo no PVP, confira a atualização antes de repetir a ação recusada. Se o banco estiver ocupado por mais de 1,5 segundo, os botões da ficha e da batalha pedem uma nova tentativa.

Para recuperar uma batalha após uma falha de edição ou substituir um painel perdido, use `!luta retomar` ou `!pvp retomar`. Para descartar o estado, use `!luta reset` ou `!pvp reset`.
