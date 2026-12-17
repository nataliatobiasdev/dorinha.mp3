"""Tutoriais de configuração da revisão agêntica (HTML simples para QTextBrowser)."""

SUMMARY = {
    "gemini": "Grátis, sem cartão. A cota diária é limitada e o Google pode usar o texto enviado no plano gratuito.",
    "deepseek": "Pago por uso: precisa de saldo pré-pago (créditos) na conta. Barato e rápido.",
}

GEMINI = """
<h2>Configurar o Gemini (grátis)</h2>
<p>O Gemini tem um <b>plano gratuito</b> que não pede cartão de crédito. É a opção recomendada para começar.</p>
<h3>1. Criar a chave</h3>
<ol>
<li>Acesse <a href="https://aistudio.google.com/apikey">aistudio.google.com/apikey</a> e entre com uma conta Google.</li>
<li>Aceite os termos do Google AI Studio, se for o primeiro acesso.</li>
<li>Clique em <b>Create API key</b> (Criar chave de API). Se pedir um projeto, deixe o Google criar um.</li>
<li>Copie a chave (começa com <code>AIza</code>), cole no campo <b>Chave da API</b> e clique em <b>Salvar</b>.</li>
</ol>
<p>A chave fica guardada no Gerenciador de Credenciais do Windows, só para o seu usuário.</p>
<h3>2. Escolher o modelo</h3>
<ul>
<li><code>gemini-3.5-flash-lite</code> (padrão): mais rápido e com a cota gratuita mais folgada.</li>
<li><code>gemini-3.6-flash</code> ou <code>gemini-3.8-flash</code>: revisão melhor, mas a cota gratuita costuma ser menor.</li>
</ul>
<p>Se o Google mudar os nomes, a lista atual está em
<a href="https://ai.google.dev/gemini-api/docs/models">ai.google.dev/gemini-api/docs/models</a>.</p>
<h3>3. Limites da conta gratuita</h3>
<ul>
<li>O plano gratuito limita <b>requisições por minuto</b>, <b>tokens por minuto</b> e <b>requisições por dia</b>.
Os números variam por modelo e mudam com o tempo. Veja os seus em
<a href="https://aistudio.google.com/rate-limit">aistudio.google.com/rate-limit</a>.</li>
<li>Os limites valem <b>por projeto</b>, não por chave: criar outra chave no mesmo projeto não aumenta a cota.</li>
<li>A cota diária renova à <b>meia-noite do horário do Pacífico</b>, por volta das 4h ou 5h em Brasília.</li>
<li>O Dorinha manda trechos de cerca de 12 mil caracteres. Uma palestra de 1 hora costuma gastar de 4 a 6 requisições.</li>
<li>Ao bater o limite por minuto, o Dorinha espera e tenta de novo sozinho. Se a cota do dia acabar, ele avisa,
e a transcrição local continua salva.</li>
</ul>
<h3>Privacidade</h3>
<p>A revisão envia o texto e indicadores de qualidade. O áudio fica no computador. No plano gratuito, o Google pode usar o conteúdo enviado para
melhorar os produtos dele. Para palestras confidenciais, deixe a revisão desligada: a transcrição e o texto corrido são feitos no computador.</p>
"""

DEEPSEEK = """
<h2>Configurar o DeepSeek (pago por uso)</h2>
<h3>Antes de começar: créditos</h3>
<ul>
<li>A API do DeepSeek é <b>pré-paga</b>. Sem saldo, toda revisão falha com o erro <b>402 – Insufficient Balance</b>
(saldo insuficiente). O Dorinha mostra esse aviso.</li>
<li>Criar a conta e a chave não custa nada, mas a revisão só funciona depois de adicionar créditos.</li>
<li>O custo por palestra costuma ser de centavos. Confira os preços atuais em
<a href="https://api-docs.deepseek.com/quick_start/pricing">api-docs.deepseek.com/quick_start/pricing</a>.</li>
<li>Saldo e consumo ficam em <a href="https://platform.deepseek.com/usage">platform.deepseek.com/usage</a>.</li>
</ul>
<h3>Passo a passo</h3>
<ol>
<li>Crie a conta em <a href="https://platform.deepseek.com">platform.deepseek.com</a>.</li>
<li>Em <b>Top up</b> (Recarregar), adicione créditos. Comece com um valor pequeno.</li>
<li>Em <b>API keys</b>, clique em <b>Create new API key</b>. Copie a chave, que começa com <code>sk-</code> e só aparece uma vez.</li>
<li>Cole no campo <b>Chave da API</b> e clique em <b>Salvar</b>.</li>
</ol>
<h3>Privacidade</h3>
<p>A revisão envia o texto e indicadores de qualidade. O áudio fica no computador. Os servidores do DeepSeek ficam fora do Brasil. Leia a política de
privacidade da empresa antes de enviar conteúdo sensível.</p>
"""

TUTORIALS = {"gemini": GEMINI, "deepseek": DEEPSEEK}
