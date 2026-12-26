# Central de missões

Abra `.missao`, `!missoes` ou `-missões`. Só quem abriu o painel controla seus botões. A navegação atualiza a mesma mensagem e expira após cinco minutos de inatividade. O prefixo `.` vale apenas para missão e missões, com ou sem acentos.

Na Night Vision, o [canal exclusivo](../README.md#canal-exclusivo-da-night-vision) permite testar todas as rotas e os comandos de narrador sem cargos, níveis ou intervalo entre missões. A loja fornece pergaminhos grátis. Todos os dados desse teste ficam separados das fichas oficiais.

Use `.missao ficha` nesse canal para preparar sua própria ficha de treino. O comando cria o perfil Ren da Geada se ainda não houver cadastro e preenche apenas os valores zerados com 450K de Vida, 35K de Velocidade, 250K de Fôlego, 250K de Energia e nível local 20. Não concede cargos nem altera uma luta já iniciada. A aplicação da Night Vision prepara a ficha do responsável pela equipe uma vez no primeiro início com esse recurso. Após um reset, use o comando para refazer a ficha.

## Como usar a central

- **Procurar missões** abre o catálogo com três opções por página. O primeiro menu filtra por afiliação ou tipo. O segundo abre a descrição, a dificuldade, os inimigos conhecidos e as recompensas. Só **Aceitar missão** inicia a atividade. **Voltar** conserva o filtro e a página.
- **Recomendadas** mostra opções disponíveis no canal, com prioridade para o posto e a afiliação do jogador. O bot confere novamente o acesso ao aceitar. A dificuldade em estrelas é uma estimativa. Os requisitos de cargo e de nível continuam valendo fora dos testes.
- **Missão ativa** mostra a etapa e o link da luta, o treino ou a caça em andamento. Use `!missao retomar` no canal de origem para rever o último turno salvo, inclusive após reiniciar o bot. **Histórico** guarda os resultados e recibos.
- **Bosses** reúne as rotas de rank com inimigos especiais (`-e1` ou `-e2`), as caças narradas e o registro de vitórias. Em teste, **Invocar solo** abre uma caça no canal e mostra o custo no botão. Os comandos de narrador continuam conduzindo a caça.
- **Mural** acompanha o marco de 25 missões, a semanal e a loja. **Wiki de missões** reúne as regras e atalhos. Também é possível abrir uma tela diretamente com `.missao catalogo`, `.missao recomendadas`, `.missao ativa`, `.missao mural` ou `.missao bosses`.

## Atividades exclusivas de teste

### Combate pelo chat na Night Vision

No [canal de teste](https://discord.com/channels/873215664553361478/1586032043698163883), escolha uma missão na central ou inicie pela rota. O combate solo de rank, diária, semanal e luta livre acontece inteiramente por mensagens. Cada jogador controla a própria luta. Envie um comando por vez e espere o bot responder com o dano e a vida dos dois.

Para testar com a ficha inicial, use `.missao ficha` e depois `.missao kanoe`. Experimente `!desviar` no avanço, `!defender` quando o oni girar e `!agua6` para golpear. Quando a vida dele zerar, mande `!decapitar`.

Cada ação mostra o comando, a cena de RP e o resultado na mesma resposta. Técnicas mostram o custo e, quando houver, os usos e a recarga. Em `!desviar`, o GIF acompanha o sucesso ou a falha da jogada. As dicas dos primeiros ranks incluem o comando que você pode digitar. Se o inimigo fechar a guarda, por exemplo, o bot pode indicar `!agua6` e o custo de 70K de Fôlego. Consultar golpes ou retomar a luta preserva o turno sem disparar outra animação.

O bot usa **Anexar arquivos** para enviar o GIF na resposta. Sem essa permissão, a mensagem conserva o link da cena. A central ainda precisa de **Incorporar links**. Os [GIFs do catálogo](../data/gifs_luta.json) ficam em memória após o primeiro uso. Se o endereço falhar, o arquivo ultrapassar 8 MiB ou o comando só tiver uma ilustração, a cena usa um [efeito animado local](../data/efeitos_luta/). Para restaurar um GIF, inclua o endereço direto no JSON com o nome do comando sem prefixo.

| O que fazer | Comandos |
| --- | --- |
| Agir | `!atacar`, `!desviar`, `!defender` ou o comando da técnica, como `!agua6` ou `-agua 6` |
| Consultar sem gastar turno | `!golpes` sugere opções, `!golpes agua` filtra as formas e `!golpes todos` lista os golpes disponíveis |
| Recuperar recurso | `!respirar` para Fôlego ou `!descansar` para Energia |
| Finalizar | `!decapitar` ou `!devorar`, conforme a indicação do bot |
| Rever o turno ou sair | `!missao retomar` mostra a situação atual. `!fugir` encerra sem prêmio e conta como fuga na semanal |

Fora da luta, os comandos de técnica voltam a exibir o texto de RP. O PVP e os contratos narrativos mantêm seus controles próprios.

### Como ler o inimigo nas missões de rank e na diária

| Sinal no chat | Resposta possível |
| --- | --- |
| Avança em linha reta | Desvie para revidar ou defenda para evitar dano |
| Gira o corpo | Defenda para bloquear a varredura e revidar |
| Ergue os braços | Desvie da quebra de guarda |
| Finge avançar | Ataque a abertura da finta |
| Fecha a guarda | Use uma técnica indefensável ou recupere recurso |
| Fica na ponta dos pés | Use uma técnica inevitável ou recupere recurso |

Os inimigos escolhem a ação antes de você enviar o próximo comando. A IA local compara o dano provável para os dois lados, considera a vida e o recurso restantes e dá mais peso às ações recentes. Os oponentes de quatro ou cinco estrelas avaliam também uma segunda troca. A estimativa de ataque do jogador usa seu dano básico. O golpe que você selecionar só entra no cálculo do resultado. Em até duas estrelas, o bot dá uma dica de resposta. Os efeitos especiais do adversário continuam descritos na missão.

O bot salva os contadores de ações e as recargas junto da luta. Cada novo inimigo começa com os próprios contadores. Finalizar a última etapa usa as mesmas regras de crédito, marco e d100. A escolha da diária continua por sorteio. A mudança tática fica restrita ao canal de testes da Night Vision e não altera a semanal, a caça narrada, a luta livre ou o PVP.

Na recomendação de teste, os cargos cadastrados para os pares Mizunoto/Mizunoe e Tsuchinoto/Tsuchinoe usam o nome reconhecido no Discord para resolver a divergência de cadastro. As permissões, os limites da ficha e a configuração oficial por ID permanecem iguais.

### Contratos e chefe coletivo

No mural, escolha **Investigação**, **Escolta** ou **Infiltração**. Leia as pistas antes de cada decisão. Acertar pelo menos duas das três decisões rende uma vitória no histórico e um selo no mural. As escolhas ficam no painel até o fim da história. Se o menu expirar ou o bot reiniciar, recomece o contrato. Os resultados concluídos ficam no histórico.

Em **Bosses → Mundial**, todos ajudam a quebrar os 12 selos da Sentinela do Degelo. A primeira vitória da semana de cada jogador em cada rota de rank ou contrato quebra um selo. Duas pessoas podem vencer a mesma rota e contribuir uma vez cada. O botão **Romper selos** filtra o que ainda pode contar para você. O contador considera os recibos do servidor a partir de segunda-feira à meia-noite, no horário de Brasília. O histórico permanece após um reset da ficha.

Os contratos e o objetivo coletivo não pagam itens, XP ou créditos adicionais. Fora do teste, a equipe continua responsável pelos eventos.

## Roteiro de teste

No servidor de testes `1442105700246491189`, qualquer membro pode selecionar as 18 rotas sem cargo, canal, nível ou espera entre tentativas. A ficha e o inventário desse servidor são independentes dos demais. Atributos zerados recebem valores temporários na luta. Para acelerar os testes, use `!setar @membro all 1000` na ficha de teste.

1. Abra **Recomendadas** com uma ficha de teste sem cargos e escolha **Pegadas na neve** (Mizunoto). Aceite, ataque e finalize com **Decapitar**. Confira a contagem em `!status`. O atalho `!missao rank` mantém a seleção rápida por posto.
2. Use `!missao oni1`. O personagem usa Energia e finaliza com **Devorar**. O comando antigo `-oni1` continua exibindo o texto do NPC.
3. Abra `!missao semanal` e escolha um dos lados. Use uma técnica, derrote o primeiro NPC e tente trocar de escola. Retome a missão e derrote o segundo NPC. Confira os tokens e compre um pergaminho na loja.
4. Abra `!treino pesado` e use `!treino simular` para testar a recompensa. A simulação só funciona no canal ou no servidor de testes. Para testar a interrupção, comece outro treino pesado e mande uma mensagem comum no mesmo canal.
5. Use `!boss invocar @membro`, `!boss elevar 1`, `!boss escolher 1` e `!boss vencer`. Um resultado mítico já está no máximo. No teste, a invocação e a elevação também funcionam com saldo zero.
6. Confira `!logmissoes @membro`, `!missoes historico` e a aba **Itens**. O reset individual e o global limpam o progresso atual, inclusive níveis locais, espólios, treinos e caças. O histórico é preservado.

## Missões de rank

A associação entre rank e inimigos é **provisória**. Os NPCs vieram dos comandos antigos. Os canais e cargos informados estão em [data/missoes.json](../data/missoes.json). A equipe pode alterar as sequências em `ranks` e reiniciar o bot. Cada missão em andamento mantém os NPCs sorteados e seus atributos.

| Comando depois de `!missao` | Encontros na versão de teste | Canal padrão |
| --- | --- | --- |
| `mizunoto` | oni1 | 1555697142486536332 |
| `mizunoe` | oni2 | Pendente |
| `kanoto` | oni3 | Pendente |
| `kanoe` | oni4 | 1555697131120107585 |
| `tsuchinoto` | oni2 → oni3 | Pendente |
| `tsuchinoe` | oni-e1 | 1555697131120107585 |
| `hinoto` | oni4 → oni-e1 | Pendente |
| `hinoe` | oni5 | 1555697127710134354 |
| `kinoto` | oni6 | Pendente |
| `kinoe` | oni7 | 1555697041487691807 |
| `hashira1` | oni6 → oni8 | 1555696971342151762 |
| `hashira2` | oni-e2 | 1555697051407355955 |
| `oni1` | slayer1 | 1555697233016524810 |
| `oni2` | slayer2 | 1555697031425818708 |
| `inferior1` | slayer3 | 1555697036123308053 |
| `inferior2` | slayer-e1 → slayer2 | 1555696972869148735 |
| `superior1` | slayer4 → slayer-e2 | 1555697184626966568 |
| `superior2` | slayer5 | 1555697129584992309 |

O bot confere a raça e os cargos do Discord. Para um caçador com mais de um posto vale o maior cadastrado. Híbridos usam as rotas humanas quando possuem os cargos de caçador. O cargo geral de Hashira libera as duas rotas da classe. Para onis, o grupo atual libera suas duas alternativas, com prioridade para Superior, depois Inferior, depois Oni comum. O tempo de espera é compartilhado entre rotas de rank e começa na vitória. São 20 minutos para humanos e 40 para onis.

Cada vitória faz um d100. A partir de 96, o jogador recebe um Pergaminho Místico. A cada 25 conclusões o bot soma 50K à Vida, Velocidade e Fôlego ou Energia. Também entrega dois de cada roll básico, exceto Prodígio, que recebe um. Marca e Marechi seguem fora do conjunto básico. Esses créditos são diretos. O jogador pode usar **Diária** para praticar contra um NPC aleatório a cada 24 horas, sem alterar o contador de rank. A luta livre `!luta` também não paga prêmios da central.

## Configuração da equipe

- Um administrador com **Gerenciar servidor** pode usar `!canalmissao mizunoe` dentro do destino. Troque a chave por qualquer rank, `semanal` ou `boss`. Para bosses o comando acrescenta canais aos dois extremos informados. Cadastre os canais intermediários individualmente. Para restaurar os padrões de uma chave, use `!canalmissao mizunoe padrao`. As cinco rotas sem canal ficam bloqueadas fora do teste até serem configuradas.
- Registradores usam `!nivelmissao @membro 20` depois de conferir o Arcane e `!logmissoes @membro 2` para a segunda página de recibos. Níveis e money são locais. Não há sincronização com Arcane ou UnbelievaBoat.
- **Eventos** aponta para o canal de avisos. O agendamento e a seleção dos participantes continuam com a organização.

## Semanal

A partir do nível 15, abra **Semanal** na categoria **Missão Semanal** ou no canal configurado. Os dois sorteios usam os pesos do catálogo antigo. O segundo oponente recebe os benefícios próprios da classe de elite, indicados no painel para a narração. Os efeitos especiais dessas habilidades continuam sob interpretação do narrador. Os valores de vida e dano básicos em `weekly_first` e `weekly_final` são provisórios, em milhares. Cada habilidade efetiva soma 25K a ambos os NPCs e possuir ao menos uma escola mítica soma 100K. A lista inicial de míticas usa Sol, Doma e Akaza e pode ser ajustada em `mythical_roles`.

A primeira técnica de respiração ou Kekkijutsu fixa a escola até o fim da missão. A vida e o recurso continuam na etapa seguinte. A vitória rende de 1 a 4 tokens pelo primeiro NPC e de 2 a 10 pelo final, mais 2 pela conclusão. A nova tentativa fica disponível sete dias após a vitória. Derrota e fuga não rendem tokens. A fuga, inclusive por `!missao abandonar` ou `!luta reset`, bloqueia a semanal por três dias. A loja da central e `!pergaminho` trocam 5 tokens por um pergaminho.

## Caça narrada

O narrador usa o cargo `1126163200728105070`. Confirme com o grupo quem vai pagar antes da invocação e de uma elevação. A equipe confere a composição permitida no canal `1558274534472294450`. O bot verifica nível 20, mesma raça, posto a partir de Mizunoe ou Oni Especial e a restrição de um único acompanhante oni comum ou inferior para uma Lua Superior.

1. `!boss invocar @líder [@aliados]` consome um pergaminho do primeiro participante e faz dois sorteios no catálogo da raça adversária. `!boss` consulta a caça do canal.
2. `!boss elevar 2` usa mais um pergaminho do líder e sorteia a segunda opção na raridade seguinte. É permitida uma elevação por caça.
3. `!boss escolher 1` fixa o adversário e exibe o texto original. A equipe conduz a luta e dobra os usos das formas do boss se o desafiante usar mais de uma escola. Habilidades e formas de família ficam fora dessa regra.
4. O narrador usa `!boss vencer`, `!boss derrota` ou `!boss cancelar`. Os pergaminhos consumidos não são reembolsados. O bot entrega os prêmios da raridade e sorteia os drops com d10. Itens especiais ficam em **Espólios** na aba de itens. Upgrades de cargo e escolhas pendentes aparecem no recibo para validação manual. Os comandos antigos de narração continuam disponíveis sem movimentar o inventário.

## Treinos

- `!treino basico 3` dura três horas. Aceita de uma a cinco horas com ganho fixo de 10K ao concluir e espera de 12 horas.
- `!treino-pesado` dura dez minutos. Rende 10K ou 20K com o cargo de prodígio. A espera é de 16 horas. O bot observa mensagens e interações que recebe enquanto estiver conectado. Não consegue comprovar presença silenciosa nem atividade durante uma queda.
- `!treino grupo 2` abre um convite de duas horas. Os participantes entram pelo botão e o líder confirma o início. Para os testes, o convite aceita de duas a dez pessoas e de uma a cinco horas. Cada hora rende 20K e um roll aleatório de família, escola ou sentido por pessoa. O bot acompanha o tempo e a equipe acompanha o duelo.
- `!treino concluir` resgata o treino no canal de origem. Uma pessoa conclui para o grupo inteiro. `!treino cancelar` encerra sem prêmio para todos.
