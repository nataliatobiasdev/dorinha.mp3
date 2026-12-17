# Dorinha — transcrição de palestras e aulas no Windows

**Português** · [English](README.en.md)

A Dorinha transforma em texto vídeos e áudios em português de palestras, aulas, reuniões e entrevistas, direto no seu computador. A transcrição usa o Whisper localmente: **o áudio nunca sai da sua máquina**. Se quiser, a DeepSeek pode revisar o texto e avaliar a qualidade da transcrição.

![Página da demanda com selo de qualidade](docs/screens/5-demanda-ressalvas.png)

## Baixar

**[⬇ Baixar o instalador da Dorinha para Windows](https://github.com/nataliatobiasdev/dorinha.mp3/releases/latest/download/Dorinha-Instalador.exe)**

Esse link sempre entrega a versão mais recente. Também dá para ver todas as versões e as novidades de cada uma na [página de releases](https://github.com/nataliatobiasdev/dorinha.mp3/releases).

- Windows 10 ou 11, 64 bits.
- Não precisa de permissão de administrador nem de Python: tudo vem no instalador.
- Na primeira vez que você usa cada modelo, a Dorinha baixa esse modelo da internet (de cerca de 75 MB a 3 GB, conforme o modelo).
- Se o Windows mostrar "O Windows protegeu o computador", clique em **Mais informações** → **Executar assim mesmo**. O aviso aparece porque o instalador ainda não tem assinatura digital.

## Como usar

1. **Arraste o vídeo ou áudio** para a área "Arraste o vídeo ou áudio aqui", ou clique nela para escolher o arquivo. Ela aceita MP4, MKV, MOV, AVI, WEBM, MP3, M4A, WAV, FLAC, OGG, AAC, WMA e OPUS. Se o arquivo estiver no Google Drive, baixe-o antes.
2. Em **Salvar em**, escolha a pasta onde as transcrições vão ficar. O padrão é Documentos.
3. Escolha o **Modelo**:

   | Modelo | Quando usar |
   |---|---|
   | `tiny` | Mais rápido, menos preciso. |
   | `base` | Rápido. Bom para testes. |
   | `small` | Leve e equilibrado. |
   | `medium` | Equilibrado. **Recomendado.** |
   | `large-v3` | Mais preciso e mais lento. Usa mais memória. Bom para gravações difíceis. |

4. Se quiser, ligue **Revisar com DeepSeek** (veja [abaixo](#revisão-com-a-deepseek-opcional)).
5. Clique em **Transcrever** (ou **Transcrever e revisar**).

![Formulário pronto para transcrever](docs/screens/3-pronto.png)

### Acompanhe o progresso em 7 etapas

Durante o trabalho, a tela mostra a etapa atual, a porcentagem total e uma estimativa de tempo:

1. Extração do áudio
2. Análise da qualidade
3. Limpeza do áudio
4. Ajuste de volume
5. Transcrição
6. Revisão com IA
7. Documento final

A Dorinha só limpa o ruído e ajusta o volume quando o áudio precisa. Quando não precisa, essas etapas aparecem como puladas. A revisão também aparece como pulada se estiver desligada. A estimativa de tempo é aproximada e aparece depois que há dados suficientes para calcular.

![Progresso em 7 etapas](docs/screens/4-progresso.png)

### A página da demanda

Cada transcrição vira uma **demanda**: uma pasta própria, com data e nome do arquivo. Ao terminar, abre a página da demanda, com:

- **Selo de qualidade** (só com a revisão ligada):
  - **Aprovada**: a revisão não encontrou problemas.
  - **Com ressalvas**: há trechos para conferir com o áudio.
  - **Confira o áudio**: a transcrição pode estar comprometida, e nesse caso o texto revisado não é gerado.
- **Arquivos** principais: o documento Word, o texto revisado, a transcrição original e o áudio tratado.
- **Detalhes técnicos**: o diagnóstico do áudio, as amostras do início, meio e fim, a confiança por segmento, a avaliação da IA e os tempos de cada etapa.
- Botões **Abrir documento** e **Abrir pasta**.

![Demanda reprovada](docs/screens/6-demanda-reprovada.png)

### Barra lateral

- **Nova transcrição** volta ao formulário.
- **Recentes** lista as demandas da pasta escolhida em "Salvar em". As mais novas ficam no topo.
- **Abrir outra demanda** abre uma demanda que está em outra pasta.

## Revisão com a DeepSeek (opcional)

A revisão vem **desligada**. Ligada, a Dorinha envia **só o texto** da transcrição (nunca o áudio) para a API da [DeepSeek](https://www.deepseek.com/). A DeepSeek normaliza a pontuação, aponta trechos sem coesão e dá o selo de qualidade. Antes de enviar, a Dorinha pede a sua confirmação.

Sem a revisão, nada vai para a internet além do download dos modelos.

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
   1. Ligue **Revisar com DeepSeek**.
   2. Cole a chave em **Chave da API**.
   3. Clique em **Salvar**.

### Onde a chave fica guardada

- A chave fica no **Gerenciador de Credenciais do Windows**, só para o seu usuário. A Dorinha preenche a chave sozinha nas próximas vezes.
- Ela nunca vai para arquivos, logs ou para a pasta da demanda.
- Para apagar a chave do computador, clique em **Remover**.
- Se a sua chave vazar, apague-a em [API keys](https://platform.deepseek.com/api_keys) e crie outra.

## O que fica na pasta da demanda

| Arquivo | O que é |
|---|---|
| `transcricao.docx` / `transcricao_e_avaliacao.docx` | Documento Word, sem ou com a revisão |
| `transcricao_original.txt` | Texto bruto do Whisper |
| `texto_normalizado.txt` | Texto revisado. Só existe quando a revisão não reprova o texto. |
| `audio_original.wav` / `audio_melhorado.wav` | Áudio extraído e áudio tratado |
| `amostras/` | Trechos de até 10 s do início, do meio e do fim |
| `diagnostico_audio.json`, `segmentos.jsonl`, `confianca_transcricao.json`, `avaliacao_qualidade.json`, `tempos_processamento.json` | Detalhes técnicos |
| `demanda.json` | Resumo da demanda. Guarda o caminho do vídeo, mas não copia o vídeo. |

Os arquivos WAV não são comprimidos e podem ficar grandes. Se você não precisar deles, pode apagá-los depois.

## Dicas e limites

- **Confira sempre com o áudio.** A transcrição pode ter erros, omissões ou dados sensíveis. O selo de qualidade é uma sugestão, não uma garantia.
- **GPU NVIDIA:** se houver uma placa compatível com CUDA, a Dorinha usa a GPU. Se ela falhar, a Dorinha continua na CPU sem perder o que já transcreveu.
- **Erro "Unable to open file 'model.bin'" logo após instalar:** feche a Dorinha pelo X, abra de novo e transcreva outra vez. O modelo já baixado continua no computador.
- **Áudio fraco ou com ruído:** a Dorinha mede o volume e o ruído e só corrige quando o arquivo inteiro e as amostras concordam. Ela não corrige eco, voz robotizada nem falhas de codec.
- **Texto muito repetitivo ou com confiança muito baixa:** a Dorinha pula a revisão online, sem custo, e entrega o texto bruto com um aviso.
- Se a revisão falhar, a transcrição e os áudios continuam na pasta da demanda.

## Para desenvolvedores

<details>
<summary>Rodar do código-fonte, testes e compilação</summary>

O projeto usa Python 3.11 e PySide6 (Qt Widgets). A interface fica em `dorinha_ui/` (design system em `docs/DESIGN_SYSTEM.md`). O processamento fica em `pipeline.py`, `adaptive_audio.py`, `quality_gate.py` e `model_runtime.py`.

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe app.py
```

Testes (sem abrir janelas):

```powershell
$env:QT_QPA_PLATFORM='offscreen'; .venv\Scripts\python.exe -m unittest discover -s tests -v
```

Instalador: com Inno Setup 6 instalado, rode `powershell -ExecutionPolicy Bypass -File .\build.ps1`. O resultado sai em `installer-output\Dorinha-Instalador.exe`. O build roda os testes, empacota `app.py` com PyInstaller, executa `--self-test` e `--ui-test` no executável e gera o instalador. O GitHub Actions faz o mesmo a cada push.

</details>
