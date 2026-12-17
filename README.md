# Dorinha

Aplicação Windows para transcrever palestras localmente e revisar o texto com a API do DeepSeek. Baixe o vídeo do Google Drive para o computador antes de selecioná-lo; o aplicativo não acessa o Drive diretamente.

## Uso

1. Instale e abra o Dorinha. Selecione o vídeo ou áudio e a pasta de saída.
2. Se desejar, ative **Revisar com DeepSeek**. A revisão vem desativada. Quando estiver ativa, informe uma chave da API do DeepSeek com saldo disponível e clique em **Salvar**. A chave também é salva ao iniciar a revisão e será carregada nas próximas aberturas. Ela fica no Gerenciador de Credenciais do Windows, para o usuário atual, e pode ser removida pelo botão **Remover**. Com a revisão desativada, a aplicação não exige chave nem envia texto ao DeepSeek.
3. Escolha o modelo local: `small` é mais rápido, `medium` é o padrão e `large-v3` exige mais memória e tempo, mas pode reconhecer melhor gravações difíceis.
4. Se a revisão estiver ativa, confirme o envio da transcrição ao DeepSeek. O áudio permanece no computador. O modelo local é baixado automaticamente na primeira utilização de cada opção, exigindo internet e espaço em disco; o arquivo de modelo é armazenado no cache do usuário. A revisão também requer internet e pode gerar custos na API.
5. Cada execução cria uma pasta própria. Ela contém o áudio extraído (`audio_original.wav`), a versão tratada (`audio_melhorado.wav`), amostras de até 10 segundos do início, meio e fim, `diagnostico_audio.json`, a transcrição em TXT e DOCX, `segmentos.jsonl` com os indicadores por segmento e `confianca_transcricao.json`. Com revisão ativa, acrescenta a avaliação em JSON e um documento com o resultado; o texto normalizado é salvo apenas quando a avaliação não for reprovada. Os arquivos e a pasta de amostras podem ser abertos pela árvore da aplicação. O arquivo `demanda.json` registra o caminho do vídeo de origem; o vídeo não é copiado.

Sem revisão, não há avaliação nem texto normalizado. Os áudios WAV sem compressão podem ocupar bastante espaço. Caso a revisão falhe, os áudios, a transcrição original e seu documento permanecem na pasta criada. Uma interrupção durante a transcrição pode deixar apenas texto parcial. Arquivos ainda não criados aparecem indicados na árvore.

O diagnóstico mede LUFS integrado, proporção de amostras próximas ao limite digital, contraste de energia e planicidade espectral em janelas de 20 ms. Esse contraste é um indicador aproximado, não uma medida calibrada de SNR. A comparação das três amostras identifica concordância, divergência ou resultado inconclusivo; ela não garante representar os trechos entre as amostras. Em arquivos curtos, as amostras se sobrepõem e a aplicação evita correções globais automáticas. Quando o arquivo e as três amostras independentes apontam baixo volume, aplica compressão leve e loudnorm com alvo -16 LUFS, desde que não haja clipping detectado. Quando apontam ruído de forma consistente, aplica redução local moderada com noisereduce em blocos; caso contrário, conserva o áudio extraído. Como proteção contra degradação, não normaliza indiscriminadamente nem aplica ganho quando detecta clipping. Codec, fala robotizada e eco não são diagnosticados nem restaurados automaticamente. Os arquivos registram as limitações e tratamentos, e a amostragem pode deixar de detectar mudanças fora das janelas.

O faster-whisper roda na CPU. Seus indicadores `avg_logprob` e `no_speech_prob` são salvos por segmento, mas não representam probabilidades calibradas de correção. A revisão opcional envia apenas texto e metadados técnicos, sem as faixas de áudio, ao DeepSeek e exige resposta JSON validada. A avaliação é uma sugestão sobre coesão, não um diagnóstico acústico ou uma garantia factual. Repetições evidentes e `avg_logprob` médio abaixo de -1,2 recebem aviso local. Se qualquer trecho for reprovado pela IA, o documento final apresenta apenas a transcrição bruta e um alerta. Compare sempre com o áudio: o texto pode conter erros, omissões ou dados sensíveis.

A barra na parte inferior indica a etapa atual, ação e falhas. Durante a transcrição, mostra a proporção do áudio já percorrida e, após dados suficientes, uma estimativa de tempo para essa etapa. Preparação, download do modelo e revisão não têm duração conhecida antecipadamente; nesses momentos a barra indica atividade ou trechos concluídos, sem prometer tempo total.

## Compilação no Windows

Instale Python 3.11 e Inno Setup 6 no computador de desenvolvimento e execute `powershell -ExecutionPolicy Bypass -File .\build.ps1`. O resultado será `installer-output\Dorinha-Instalador.exe`. O instalador inclui o interpretador Python, bibliotecas e FFmpeg; não é necessário instalar essas dependências na máquina de uso. O modelo de reconhecimento é baixado no primeiro uso, não está incluído no instalador. A compilação requer acesso à internet para obter dependências. O fluxo GitHub Actions também gera o instalador como artefato.

O DeepSeek recebe blocos de texto por meio da [API de chat](https://api-docs.deepseek.com/api/create-chat-completion/). A aplicação rejeita respostas interrompidas para evitar apresentar uma revisão incompleta como concluída.

