# NearbyClass: rede de sala de aula sem internet para o MIT App Inventor

[English version](README.en.md) · [Documentação completa em inglês, com capturas dos blocos](docs/DOCUMENTATION.md)

**Download:** [`io.github.danielpaz.nearbyclass.aix`](dist/io.github.danielpaz.nearbyclass.aix) (≈ 70 KB) · App de exemplo: [`QuizDaTurma.aia`](demo/QuizDaTurma.aia) · Licença Apache 2.0 · Android, todos os níveis de API suportados pelo App Inventor

Com a NearbyClass, celulares na mesma sala conversam entre si **sem internet**. Um aparelho (normalmente o do professor) **cria uma sala**. Os outros **encontram a sala sozinhos** e entram. A partir daí, qualquer um envia texto, números, listas ou dicionários para todos, para uma pessoa ou só para o anfitrião.

Não precisa de Google Play Services, Firebase, chave de API nem conta. Funciona em tablets genéricos de escola.

## Como funciona

```
          ┌──────────── anfitrião (professor) ────────────┐
          │  hotspot ligado (dados móveis podem ficar off) │
          └──────┬─────────────┬─────────────┬────────────┘
                 │ Wi-Fi local │             │
             aluno 1        aluno 2       aluno 3
```

- **Descoberta:** o anfitrião anuncia a sala a cada segundo, por broadcast UDP (porta 47474) e por DNS-SD (mDNS). Os participantes ouvem esses anúncios.
- **Conexão:** cada participante abre uma conexão TCP com o anfitrião, que repassa as mensagens. É uma rede em estrela.
- **Detecção de queda:** os aparelhos trocam sinais a cada 4 s. Quem fica 15 s sem responder é considerado desconectado.
- **Rede:** pode ser o hotspot do celular do anfitrião (recomendado, porque não depende da escola) ou uma Wi-Fi comum em que todos estejam conectados.

## Instalação

1. No App Inventor, abra a paleta e use **Extension → Import extension**. Escolha o arquivo `.aix`.
2. Arraste o componente **NearbyClass** para a tela. Ele é não visível.

## Propriedades

| Propriedade | Padrão | Para que serve |
|---|---|---|
| `DisplayName` | (vazio = modelo do aparelho) | Nome mostrado aos outros. Se o nome já existir na sala, o anfitrião acrescenta um número: "Ana (2)". |
| `ServiceId` | `nearbyclass` | Só aparecem as salas com o mesmo `ServiceId`. Use um valor por atividade (ex.: `quiz-7A`) para que apps diferentes na mesma sala não se misturem. |
| `MaxParticipants` | 50 | Limite de participantes, sem contar o anfitrião. |
| `IsHost`, `IsConnected`, `IsDiscovering` | só leitura | Estado atual. |
| `RoomName`, `MyName` | só leitura | Nome da sala e nome que a sala atribuiu a este aparelho. |

## Blocos

### Anfitrião
| Bloco | O que faz |
|---|---|
| `CreateRoom(name)` | Cria a sala e começa a anunciá-la. Dispara `RoomCreated`. |
| `CloseRoom()` | Fecha a sala. Todos recebem `Disconnected("room closed")`. |
| `RemoveParticipant(participant)` | Remove alguém. A pessoa recebe `Disconnected("removed")`. |
| `RoomAddress()` | Endereço `ip:porta` para entrada manual. |

### Participante
| Bloco | O que faz |
|---|---|
| `StartDiscovery()` / `StopDiscovery()` | Começa ou para de procurar salas. Dispara `RoomFound` e `RoomLost`. |
| `FoundRooms()` | Lista com os nomes das salas encontradas (bom para um ListPicker). |
| `JoinRoom(roomOrAddress)` | Entra pelo nome da sala (`"Turma 7A"`) ou pelo endereço (`"192.168.43.1:40123"`). |
| `LeaveRoom()` | Sai da sala. |
| `SendToHost(message)` | Mensagem privada para o anfitrião, como a resposta de um quiz. |

### Todos
| Bloco | O que faz |
|---|---|
| `SendToAll(message)` | Envia para todos os outros da sala. |
| `SendTo(participant, message)` | Mensagem privada para uma pessoa. |
| `Participants()` | Lista com todos da sala, incluindo o anfitrião e você. |
| `LocalIPAddress()` | IP deste aparelho na rede local. |

`message` pode ser texto, número, booleano, **lista** ou **dicionário**. Chega do outro lado com o mesmo tipo.

### Eventos
| Evento | Quando acontece |
|---|---|
| `RoomCreated(room, address)` | A sala está no ar. |
| `RoomFound(room, host, address)` / `RoomLost(room, address)` | Uma sala apareceu ou sumiu durante a descoberta. |
| `Connected(room, myName, participants)` | Você entrou na sala. |
| `ParticipantJoined(name)` / `ParticipantLeft(name)` | Alguém entrou ou saiu (inclusive por queda de conexão). |
| `MessageReceived(sender, message, isPrivate)` | Chegou mensagem. `isPrivate` = enviada só para você. |
| `Disconnected(reason)` | Você saiu da sala. `reason`: `left`, `room closed`, `removed`, `room full`, `connection lost`. |
| `ErrorOccurred(method, message)` | Algo deu errado. `method` indica qual bloco causou o erro. |

## App de exemplo: Quiz da Turma

O arquivo [`demo/QuizDaTurma.aia`](demo/QuizDaTurma.aia) é um projeto pronto, com a extensão embutida (Projects → Import project (.aia)). O mesmo app tem os modos professor e aluno; o script `demo/build_aia.py` gera o projeto a partir do `.aix`.

## Receita: quiz da turma

**App do professor**
1. `Screen1.Initialize` → `NearbyClass1.DisplayName ← "Prof"` → `CreateRoom("Turma 7A")`
2. `RoomCreated` → mostrar `address` numa Label (serve de plano B para entrada manual)
3. Botão "Próxima pergunta" → `SendToAll(dicionário {pergunta: "2+2?", opcoes: ["3","4","5"], n: 1})`
4. `MessageReceived` com `isPrivate = true` → somar a resposta (`message`) ao placar de `sender`

**App do aluno**
1. Botão "Procurar" → `StartDiscovery`
2. `RoomFound` → `ListPicker1.Elements ← FoundRooms()`
3. `ListPicker1.AfterPicking` → `DisplayName ← TextBox1.Text` → `JoinRoom(ListPicker1.Selection)`
4. `MessageReceived` (vindo do anfitrião) → mostrar a pergunta e as opções
5. Botão da opção → `SendToHost(dicionário {n: 1, resposta: "4"})`
6. `Disconnected` → voltar para a tela inicial

Dica: professor e alunos podem usar **o mesmo app**, com um botão "Sou professor" que chama `CreateRoom`.

## Dicas e limitações

- **Use o hotspot do anfitrião.** Muitas redes Wi-Fi de escola e corporativas isolam os clientes (*client isolation*) e bloqueiam a descoberta e as conexões entre aparelhos. No hotspot isso não acontece.
- **Se a descoberta não encontrar a sala** (rede que bloqueia broadcast/mDNS), o aluno pode entrar digitando o endereço mostrado em `RoomCreated` ou `RoomAddress()`.
- **Tamanho da turma:** o hotspot de um celular costuma aceitar de 10 a 30 aparelhos, conforme o modelo. Para turmas grandes, use um roteador Wi-Fi comum, mesmo sem internet.
- **Mensagens:** feitas para dados de jogo e quiz (até dezenas de KB). Não servem para enviar fotos ou vídeos grandes.
- **Sem criptografia:** não envie dados sensíveis. Qualquer um com o mesmo `ServiceId` na rede pode ver e entrar na sala.
- **Android 17+:** o Google prevê uma permissão de "rede local" para apps que miram as versões futuras do Android. Hoje o App Inventor mira versões anteriores e a extensão funciona sem essa permissão.
- **Somente Android.** Extensões do App Inventor não rodam no iOS.

## Testes

O protocolo foi testado com o código real da extensão rodando na JVM (anfitrião e 5 participantes na mesma máquina, com stubs das APIs do Android): descoberta por broadcast, filtro por ServiceId, nomes duplicados, mensagens para todos, privadas e para o anfitrião, listas e dicionários, remoção, saída, sala cheia, reentrada, erros de uso, fechamento da sala, `RoomLost` e heartbeat em conexão ociosa. 40/40 verificações passaram. Veja `test/Harness.java`.

Falta testar em celulares reais: a descoberta por DNS-SD (NsdManager) e o comportamento do hotspot em diferentes fabricantes.

## Compilar a partir do código-fonte

1. Clone `mit-cml/appinventor-sources`.
2. Copie `src/io` para `appinventor/components/src/`.
3. Em `appinventor/`, rode `ant extensions`.
4. O `.aix` sai em `appinventor/components/build/extensions/`.

Observação: compile com `ant -Dlang.version=1.8 extensions`. O servidor de compilação do App Inventor roda Java 11 e recusa classes compiladas para versões mais novas.
