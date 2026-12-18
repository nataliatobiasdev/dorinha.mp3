# Dorinha — transcrição de palestras e aulas no Windows

**Português** · [English](README.en.md)

A Dorinha transforma em texto vídeos e áudios em português de palestras, aulas, reuniões e entrevistas, direto no seu computador. A transcrição usa o Whisper localmente: **o áudio nunca sai da sua máquina**. O texto sai corrido, em parágrafos e com pontuação ajustada no próprio computador. Se quiser, uma IA (Gemini ou DeepSeek) pode revisar o texto e avaliar a qualidade da transcrição.

![Dorinha piscando e mudando de expressão durante a transcrição](docs/screens/dorinha.gif)

[**Baixar para Windows**](https://github.com/nataliatobiasdev/dorinha.mp3/releases/latest/download/Dorinha-Instalador.exe) · [Como usar](#como-usar) · [Revisão com IA](#revisão-com-ia-opcional)

## Novidades da versão 0.4.3

- **Revisão recuperável.** Se a IA estiver indisponível ou ocorrer outro erro de revisão, a transcrição continua acessível. A demanda oferece uma nova tentativa usando o texto salvo, sem transcrever o áudio novamente.
- **Mensagens mais claras.** A Dorinha explica erros conhecidos de acesso, conexão, limite de solicitações e indisponibilidade do provedor.
- **Ícone no Windows.** O ícone da janela e dos atalhos foi reforçado para aparecer corretamente na barra de tarefas.

### Novidades da versão 0.4.2

- **Transcrição preservada.** Frases suspeitas são mantidas para conferência. A comparação de tratamentos agora usa o áudio correto e, se falhar, informa que o modo automático foi usado.
- **Revisão mais segura.** Divergências grandes, alterações de números ou negações mantêm o trecho original e sinalizam revisão incompleta. Confira sempre o resultado com o áudio.
- **Interrupção e arquivos.** A interrupção é registrada, os documentos são gravados com proteção da versão anterior e o histórico permite remover uma demanda da lista sem apagar os arquivos.
- **Resumo fiel.** O painel distingue áudio original e tratado, apresenta avisos e indica quando a cobertura da fala é uma estimativa disponível.

## Baixar

**[⬇ Baixar o instalador da Dorinha para Windows](https://github.com/nataliatobiasdev/dorinha.mp3/releases/latest/download/Dorinha-Instalador.exe)**

Esse link sempre entrega a versão mais recente. Também dá para ver todas as versões e as novidades de cada uma na [página de releases](https://github.com/nataliatobiasdev/dorinha.mp3/releases).

- Windows 10 ou 11, 64 bits.
- Não precisa de permissão de administrador nem de Python: tudo vem no instalador.
- Na primeira vez que você usa cada modelo, a Dorinha baixa esse modelo da internet (de cerca de 1,5 GB a 3 GB, conforme o modelo).
- Se o Windows mostrar "O Windows protegeu o computador", clique em **Mais informações** → **Executar assim mesmo**. O aviso aparece porque o instalador ainda não tem assinatura digital.

### Atualizar a Dorinha

Desde a versão 0.4.0, a Dorinha procura atualizações no GitHub. Você escolhe quando instalar.

- Ao abrir, ela procura uma versão nova (no máximo uma vez por dia). Se houver, aparece o botão **Atualizar para X** no rodapé da barra lateral. Você também pode clicar em **Procurar atualização** ali.
- O botão mostra as novidades. Em **Atualizar agora**, ela baixa o instalador, confere o tamanho e o SHA-256 publicado pelo GitHub, fecha, instala em modo silencioso e abre de novo já atualizada.
- Não dá para atualizar durante uma transcrição.
- Demandas, modelos baixados e chaves de API ficam onde estão.
- A única coisa enviada é uma consulta pública ao GitHub. Para desligar a procura automática, desmarque a opção na janela de atualização.

Quem está na 0.3.3 ou antes precisa instalar a versão mais recente uma vez pelo link acima. Daí em diante, é pelo botão.

## Como usar

![Nova transcrição antes de escolher um arquivo](docs/screens/1-nova-vazia.png)

1. **Arraste o vídeo ou áudio** para a área "Arraste um vídeo ou áudio aqui", ou clique nela para escolher o arquivo. Ela aceita MP4, MKV, MOV, AVI, WEBM, MP3, M4A, WAV, FLAC, OGG, AAC, WMA e OPUS. Se o arquivo estiver no Google Drive, baixe-o antes.
2. Em **Salvar em**, escolha a pasta onde as transcrições vão ficar. O padrão é Documentos.
3. Escolha o **Modelo de transcrição**.

   | Modelo | Quando usar |
   |---|---|
   | `medium` | Equilibrado. **Recomendado.** |
   | `large-v3` | O mais preciso e o mais lento. Usa mais memória. |
   | `large-v3-turbo` | Precisão próxima à do `large-v3`, mais leve. Bom para gravações difíceis. |

   Na primeira vez que você usa um modelo, a Dorinha baixa esse modelo da internet: cerca de 1,5 GB (`medium`), 3 GB (`large-v3`) ou 1,6 GB (`large-v3-turbo`).

4. Escolha o modo de [**Tratamento do áudio**](#tratamento-do-áudio).
5. Se quiser, ative a [**Revisão com IA**](#revisão-com-ia-opcional) e escolha Gemini ou DeepSeek.
6. Clique em **Transcrever** (ou **Transcrever e revisar**).

![Formulário pronto para transcrever](docs/screens/3-pronto.png)

### Acompanhe o progresso em 7 etapas

Durante o trabalho, a tela mostra a etapa atual, a porcentagem total e o tempo decorrido:

1. Extração do áudio
2. Análise da qualidade
3. Limpeza do áudio
4. Ajuste de volume
5. Transcrição
6. Revisão com IA
7. Documento final

A Dorinha só limpa o ruído e ajusta o volume quando o áudio precisa. Quando não precisa, essas etapas aparecem como puladas. A revisão também aparece como pulada se estiver desligada.

As ondas ao lado da Dorinha são decorativas. A barra e a porcentagem indicam o progresso real. Para manter a mascote parada, desative os efeitos de animação nas configurações de acessibilidade do Windows antes de abrir a Dorinha. Também é possível definir a variável de ambiente `DORINHA_REDUCED_MOTION=1`. As etapas, a porcentagem e o relógio continuam funcionando.

![Progresso em 7 etapas](docs/screens/4-progresso.png)

Para parar, clique em **Interromper**. Confirme para encerrar no próximo ponto seguro ou escolha **Continuar** para manter a transcrição em andamento. Os arquivos já salvos permanecem na pasta.

![Confirmação para interromper a transcrição](docs/screens/2-confirmacao.png)

### A página da demanda

Cada transcrição vira uma **demanda**: uma pasta própria, com data e nome do arquivo. Ao terminar, abre a página da demanda, com:

- **Selo de qualidade** (só com a revisão ligada):
  - **Aprovada**: a revisão não encontrou problemas.
  - **Com ressalvas**: há trechos para conferir com o áudio.
  - **Confira o áudio**: a transcrição pode estar comprometida. Se a revisão online foi concluída, o texto revisado também fica disponível.
  - **Revisão incompleta**: um ou mais trechos retornaram com diferenças importantes. A Dorinha preservou o texto original desses trechos.
- **Arquivos** principais: o documento Word, o texto revisado, o texto corrido, o texto com marcações de tempo e o áudio tratado.
- **Resumo e detalhes da transcrição** mostram os dados registrados durante o processamento.
  - duração do áudio, total de palavras e etapas concluídas,
  - uma estimativa de cobertura da fala quando há dados suficientes, a confiança média do Whisper, o ritmo da fala e a velocidade da transcrição,
  - um gráfico da confiança minuto a minuto, com os minutos de menor confiança marcados em rosa (passe o mouse para ver cada minuto),
  - problemas de áudio identificados e filtros aplicados,
  - a nota da revisão da IA e os primeiros trechos marcados para conferir.
  A Dorinha sorri quando a transcrição termina sem alertas. Ela fica atenta quando há ressalvas ou minutos com baixa confiança e preocupada em caso de erro. O painel de erro mostra a causa e orienta como tentar novamente. Consulte `erro.txt` para ver os detalhes. Uma transcrição que você interrompeu não conta como erro. A confiança do Whisper é um indicador para comparar trechos, não uma porcentagem de acerto.
- **Detalhes técnicos**: o diagnóstico do áudio, até cinco amostras distintas da gravação, a confiança por segmento, a avaliação da IA e os tempos de cada etapa.
- Botões **Abrir documento** e **Abrir pasta**.

![Resumo com trechos para conferir](docs/screens/5-demanda-ressalvas.png)

<details>
<summary>Ver exemplos de transcrição aprovada e de alerta de qualidade</summary>

![Transcrição aprovada](docs/screens/7-concluida.png)

![Alerta para conferir o áudio](docs/screens/6-demanda-reprovada.png)

![Revisão incompleta com texto original preservado](docs/screens/8-revisao-incompleta.png)

</details>

### Barra lateral

- **Nova transcrição** volta ao formulário.
- **Recentes** lista as demandas da pasta escolhida em "Salvar em". As mais novas ficam no topo.
- **Abrir outra demanda** abre uma demanda que está em outra pasta.
- **Gerenciar** mostra duas ações em cada demanda. O **×** remove a entrada dos recentes e mantém os arquivos. A lixeira solicita confirmação e move a pasta inteira para a Lixeira do Windows quando a operação pode ser realizada com segurança. Pastas com arquivos adicionais ou redirecionamentos são preservadas.
- Durante a transcrição, **Interromper** para a tarefa no próximo ponto seguro e mantém os arquivos já salvos. Fechar a janela pelo X pede confirmação.

## Texto corrido (sempre, no computador)

Toda transcrição gera `transcricao.txt` e `transcricao.docx` em **texto corrido**. Os trechos são unidos, com parágrafos em pausas longas e ajustes de espaçamento, maiúsculas, pontuação e repetições. Frases suspeitas de terem sido geradas em silêncio são preservadas e sinalizadas para conferência. O arquivo `transcricao_original.txt` guarda a saída bruta, um trecho por linha.

## Versão com marcações de tempo

Além do texto corrido, cada demanda tem `transcricao_com_tempos.txt`, e a mesma versão aparece no final do `transcricao.docx`: blocos curtos, cada um começando com o instante do áudio, como `[12:34]` ou `[1:02:15]`, para achar rápido o trecho a conferir.

## Tratamento do áudio

No formulário, **Tratamento do áudio** tem três opções:

| Opção | O que faz |
|---|---|
| **Automático** (padrão) | Mede a gravação e aplica só os filtros indicados. |
| **Testar e escolher** | Compara tratamentos em até três trechos de 20 s usando o mesmo modelo Whisper. Se a comparação falhar, informa que usou o modo automático. Leva alguns minutos a mais. |
| **Desligado** | Transcreve o áudio como veio do arquivo. |

**O que é medido** (em `diagnostico_audio.json`): canais, sonoridade, distorção, ruído, zumbido, largura de banda e indícios de voz abafada ou pouco nítida. Até cinco amostras de 15 s ajudam a comparar pontos da gravação. Em arquivos curtos, amostras idênticas são analisadas uma vez.

**Tratamentos possíveis**, sempre com o motivo registrado: escolha do canal, passa-altas (70 ou 100 Hz), filtros contra zumbido, recuperação de clipping, redução de ruído com intensidade ajustada ao contraste, realce da faixa das consoantes, nivelamento dinâmico entre falantes, normalização para -18 LUFS e limitador. O resumo também vai para os documentos Word.

Eco da sala não tem remoção confiável sem IA de áudio; ele só é sinalizado.

## Revisão com IA (opcional)

A revisão vem **desligada**. Ligada, a Dorinha envia **a transcrição e dados técnicos de qualidade** (como indicadores de confiança e filtros aplicados) para a IA escolhida, que corrige pontuação e grafia, organiza os parágrafos, aponta trechos sem coesão e dá o selo de qualidade. Antes de enviar, a Dorinha pede a sua confirmação. Cada aba tem um botão **Como configurar** com o passo a passo.

Se a revisão não puder ser concluída, a transcrição local continua disponível. A mensagem informa a causa conhecida e, na página da demanda, **Tentar revisão novamente** envia o texto salvo após sua confirmação. O áudio não é extraído nem transcrito novamente. Se o provedor estiver temporariamente indisponível, aguarde antes de tentar de novo.

![Revisão indisponível com opção para tentar novamente](docs/screens/9-revisao-indisponivel.png)

A Dorinha verifica sinais de divergência entre cada resposta e o texto enviado. Quando encontra diferenças importantes, mantém o trecho original e marca a revisão como incompleta. Essa verificação não garante fidelidade, então confira a gravação.

- **Gemini (primeira aba):** grátis e sem cartão, pelo [Google AI Studio](https://aistudio.google.com/apikey). O plano gratuito tem limites por minuto e por dia, por projeto. A cota diária renova à meia-noite do horário do Pacífico. Seus limites aparecem em [aistudio.google.com/rate-limit](https://aistudio.google.com/rate-limit). Ao bater o limite por minuto, a Dorinha espera e tenta de novo. No plano gratuito, o Google pode usar o texto enviado para melhorar os produtos dele.
- **DeepSeek:** pago por uso, com saldo pré-pago (detalhes abaixo).

Com a revisão desativada, a transcrição fica no computador. O download de modelos e a consulta de atualizações ainda podem usar a internet.

### DeepSeek

### Por que precisa de saldo?

A API da DeepSeek é um serviço **pago por uso**, separado do chat gratuito do site e do app da DeepSeek. Cada revisão consome *tokens* (pedaços de texto), e o custo sai de um **saldo pré-pago** na sua conta da plataforma de desenvolvedores. Com o saldo zerado, a API recusa a chamada com o erro **402 Insufficient Balance**, e a revisão falha. Mesmo assim, a transcrição original fica salva.

O custo é baixo: uma palestra de uma hora costuma custar alguns centavos de dólar. Os preços atuais estão em [Modelos e preços](https://api-docs.deepseek.com/quick_start/pricing).

### Passo a passo: criar a conta e a chave da API

1. Acesse **[platform.deepseek.com](https://platform.deepseek.com/)** e crie a sua conta (ou entre nela). Essa é a plataforma de desenvolvedores, diferente do chat.
2. **Coloque saldo:**
   1. No menu, abra **Top up** ([platform.deepseek.com/top_up](https://platform.deepseek.com/top_up)).
   2. Escolha um valor. Poucos dólares já rendem muitas revisões.
   3. Pague com uma das formas oferecidas na página (cartão de crédito, PayPal ou outras, conforme o seu país).
   4. Confira o saldo em **Usage** / **Billing**. O saldo pode levar alguns minutos para aparecer.
3. **Crie a chave:**
   1. Abra **API keys** ([platform.deepseek.com/api_keys](https://platform.deepseek.com/api_keys)).
   2. Clique em **Create new API key**.
   3. Dê um nome, por exemplo `Dorinha`, e confirme.
4. **Copie a chave na hora.** Ela começa com `sk-`, e a DeepSeek mostra a chave completa uma única vez. Se perder, apague essa chave e crie outra.
5. Na Dorinha:
   1. Ligue a **Revisão com IA** e escolha a aba **DeepSeek**.
   2. Cole a chave em **Chave da API**.
   3. Clique em **Salvar**.

### Onde a chave fica guardada

- A chave fica no **Gerenciador de Credenciais do Windows**, só para o seu usuário. Cada provedor tem a sua chave. A Dorinha preenche as chaves sozinha nas próximas vezes.
- Ela nunca vai para arquivos, logs ou para a pasta da demanda.
- Para apagar a chave do computador, clique em **Remover**.
- Se a sua chave vazar, apague-a em [API keys](https://platform.deepseek.com/api_keys) e crie outra.

## O que fica na pasta da demanda

| Arquivo | O que é |
|---|---|
| `transcricao.docx` | O documento Word, um só: alertas, qualidade do áudio, texto revisado pela IA (quando houver revisão), texto corrido e a versão com marcações de tempo |
| `transcricao.txt` | Texto corrido, em parágrafos, normalizado no computador |
| `transcricao_com_tempos.txt` | Transcrição em blocos com marcações de tempo `[mm:ss]` |
| `transcricao_original.txt` | Texto bruto do Whisper, um trecho por linha |
| `texto_normalizado.txt` | Texto após a revisão, com trechos locais preservados quando a revisão é incompleta. Ausente se a revisão foi desativada, ignorada ou falhou antes de devolver o texto. |
| `audio_original.wav` | Áudio extraído do vídeo |
| `audio_melhorado.wav` | Áudio tratado. Só existe quando algum tratamento foi aplicado; sem tratamento, a transcrição usa o áudio extraído. |
| `amostras/` | Até cinco trechos distintos de até 15 s da gravação |
| `diagnostico_audio.json`, `segmentos.jsonl`, `confianca_transcricao.json`, `avaliacao_qualidade.json`, `tempos_processamento.json` | Detalhes técnicos |
| `demanda.json` | Resumo da demanda, com nome do arquivo e opções escolhidas. O vídeo não é copiado. Demandas antigas podem guardar o caminho original. |

Os arquivos WAV não são comprimidos e podem ficar grandes. Se você não precisar deles, pode apagá-los depois.

Demandas feitas antes da versão 0.3.2 podem ter também `transcricao_e_avaliacao.docx` e `transcricao_com_tempos.docx`. Agora esse conteúdo está todo no `transcricao.docx`.

## Dicas e limites

- **Confira sempre com o áudio.** A transcrição pode ter erros, omissões ou dados sensíveis. O selo de qualidade é uma sugestão, não uma garantia.
- **GPU NVIDIA:** se houver uma placa compatível com CUDA, a Dorinha usa a GPU. Se ela falhar, a Dorinha continua na CPU sem perder o que já transcreveu.
- **Modelos:** ficam em `%LOCALAPPDATA%\Dorinha\modelos`. Um modelo no cache do Hugging Face pode ser reaproveitado. Se houver falha persistente de abertura, a Dorinha prepara outra cópia antes de substituir a existente.
- **Se algo falhar,** o arquivo `erro.txt` na pasta da demanda traz os detalhes técnicos.
- **Áudio fraco, abafado ou com ruído:** veja [Tratamento do áudio](#tratamento-do-áudio). Para gravações difíceis, o que mais ajuda é o modelo `large-v3` ou `large-v3-turbo`. Eco e voz robotizada não são removidos, só sinalizados.
- **Parte da fala sem texto:** uma estimativa de cobertura abaixo de 80% gera aviso. Essa estimativa pode estar indisponível. Confira a gravação usando a versão com marcações de tempo.
- **Texto muito repetitivo ou com confiança muito baixa:** a Dorinha pula a revisão online, sem custo, e entrega o texto bruto com um aviso.
- Se a revisão falhar, a transcrição e os áudios continuam na pasta da demanda.

## Para desenvolvedores

<details>
<summary>Rodar do código-fonte, testes e compilação</summary>

O projeto usa Python 3.12 e PySide6 (Qt Widgets). A interface fica em `dorinha_ui/` (design system em `docs/DESIGN_SYSTEM.md`). O processamento fica em `pipeline.py`, `adaptive_audio.py`, `quality_gate.py` e `model_runtime.py`.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt -c requirements-windows.lock
.venv\Scripts\python.exe app.py
```

Testes (sem abrir janelas):

```powershell
$env:QT_QPA_PLATFORM='offscreen'; .venv\Scripts\python.exe -m unittest discover -s tests -v
```

Instalador: com Inno Setup 6 instalado, rode `powershell -ExecutionPolicy Bypass -File .\build.ps1`. O resultado sai em `installer-output\Dorinha-Instalador.exe`. O build roda os testes, empacota `app.py` com PyInstaller, executa `--self-test` e `--ui-test` no executável e gera o instalador. O GitHub Actions faz o mesmo a cada push.

</details>
