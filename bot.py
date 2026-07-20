# -*- coding: utf-8 -*-
from flask import Flask, request
import requests
from twilio.twiml.messaging_response import MessagingResponse
import io
import pdfplumber
import os
import json
from datetime import datetime
from requests.auth import HTTPBasicAuth
#import google.generativeai as genai
from dotenv import load_dotenv

# Carrega as variáveis do arquivo .env
load_dotenv()

# Importa o modelo e o db apontando corretamente para o arquivo dentro da pasta models
from models.fatura import Fatura, db

app = Flask(__name__)
uri = os.environ.get('DATABASE_URL')
if uri and uri.startswith("postgres://"):
    uri = uri.replace("postgres://", "postgresql://", 1)
app.config['SQLALCHEMY_DATABASE_URI'] = uri

# Inicializa o banco de dados no App Flask
db.init_app(app)

# Cria o arquivo do banco de dados automaticamente se não existir
with app.app_context():
    db.create_all()

# Configura a chave de API do Gemini buscando do ambiente (.env)
#genai.configure(api_key=os.environ.get("GEMINI_API_KEY"))

def extrair_texto_pdf_da_url(url_midia):

    try:
        TWILIO_ACCOUNT_SID = os.environ.get('TWILIO_ACCOUNT_SID')
        TWILIO_AUTH_TOKEN = os.environ.get('TWILIO_AUTH_TOKEN')
        
        # DEBUG 1: Verifica se o Python achou o arquivo .env
        print(f"🔍 DEBUG [SID carregado]: {TWILIO_ACCOUNT_SID[:5] if TWILIO_ACCOUNT_SID else 'NÃO ENCONTRADO'}...")
        print(f"🔍 DEBUG [Token carregado]: {TWILIO_AUTH_TOKEN[:5] if TWILIO_AUTH_TOKEN else 'NÃO ENCONTRADO'}...")

        if not TWILIO_ACCOUNT_SID or not TWILIO_AUTH_TOKEN:
            print("❌ Erro: Chaves do Twilio ausentes no .env")
            return None

        resposta = requests.get(url_midia, auth=HTTPBasicAuth(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN))
        
        # DEBUG 2: Verifica o status da resposta do Twilio
        print(f"🔍 DEBUG [Status HTTP do Twilio]: {resposta.status_code}")
        
        if resposta.status_code != 200:
            print(f"❌ Erro ao baixar do Twilio. Resposta do servidor: {resposta.text}")
            return None
            
        if b"%PDF" not in resposta.content[:4]:
            print("❌ Erro: O conteúdo baixado da URL não é um PDF válido.")
            return None
                
        arquivo_pdf = io.BytesIO(resposta.content)
        texto_completo = ""
        
        with pdfplumber.open(arquivo_pdf) as pdf:
            for pagina in pdf.pages:
                texto_completo += pagina.extract_text() or ""
        
        if not texto_completo.strip():
            print("⚠️ Aviso: O PDF é uma imagem escaneada.")
            return "pdf_imagem" 
            
        return texto_completo
            
    except Exception as e:
        print(f"❌ Erro crítico no processamento: {e}")
    return None
def analisar_fatura_com_gemini(texto_fatura):
    try:
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            print("❌ Erro: GEMINI_API_KEY não configurada no arquivo .env")
            return None

        # Adicionei instruções estritas no fim do prompt para garantir o JSON puro
        prompt = f"""
        Analise o texto de uma fatura/boleto e extraia os dados abaixo estritamente no formato JSON informado.
        Se o texto fornecido NÃO for de uma fatura ou boleto válido, retorne o campo "eh_fatura" como false.

        JSON esperado:
        {{
            "eh_fatura": true,
            "emissor": "Nome simplificado da empresa",
            "valor": 0.00,
            "data_vencimento": "AAAA-MM-DD"
        }}
        
        Atenção: Retorne APENAS o JSON puro, sem nenhuma marcação de bloco de código ou markdown como ```json.

        Texto da fatura:
        {texto_fatura}
        """

        url = f"https://generativelanguage.googleapis.com/v1/models/gemini-2.5-flash:generateContent?key={api_key}"
        
        headers = {'Content-Type': 'application/json'}
        
        # Removemos o bloco de configuração que estava quebrando e deixamos o payload limpo
        payload = {
            "contents": [{
                "parts": [{"text": prompt}]
            }]
        }

        resposta = requests.post(url, headers=headers, json=payload)
        
        if resposta.status_code == 200:
            resultado_api = resposta.json()
            texto_resposta = resultado_api['candidates'][0]['content']['parts'][0]['text']
            
            # Limpeza preventiva caso a IA teime em colocar blocos de markdown
            texto_resposta = texto_resposta.strip()
            if texto_resposta.startswith("```"):
                linhas = texto_resposta.split("\n")
                if linhas[0].startswith("```"):
                    linhas = linhas[1:]
                if linhas[-1].startswith("```"):
                    linhas = linhas[:-1]
                texto_resposta = "\n".join(linhas).strip()

            dados = json.loads(texto_resposta)
            return dados
        else:
            print(f"❌ Erro na API do Gemini HTTP: {resposta.status_code} - {resposta.text}")
            return None
            
    except Exception as e:
        print(f"❌ Erro no processamento do Gemini via HTTP: {e}")
        return None

@app.route("/bot", methods=['POST'])
def bot():
    incoming_msg = request.values.get('Body', '').lower().strip()
    num_media = int(request.values.get('NumMedia', 0))
    numero_whatsapp = request.values.get('From', '')
        
    resp = MessagingResponse()
    msg = resp.message()
    responded = False

    # 1. Fluxo de Boas-vindas / Ajuda
    if incoming_msg in ['ola', 'olá', 'oi', 'bom dia', 'boa tarde', 'ajuda']:
        msg.body(
            "Olá! Bem-vindo ao assistente de faturas. 👋\n\n"
            "📥 *Para cadastrar:* Basta me enviar o arquivo PDF da sua fatura.\n"
            "✅ *Para dar baixa:* Digite *paguei [nome da empresa]* (Exemplo: _paguei nubank_)."
            "✅ *Tem alguma fatura recorrente? digite 'conta recorrente' e digite o valor da conta, a data de pagamento e o destinatário."
        )
        responded = True
    elif incoming_msg.startswith("conta recorrente"):
        msg.body(
            "Digite o nome da empresa, o valor e a data de pagamento nessa ordem separado por vírgulas. Você será lembrado quando a data de pagamento estiver próxima."
        )
        conta_recorrente = incoming_msg.replace("conta recorrente", "").split(",")
        nome_empresa = conta_recorrente[0]
        valor = conta_recorrente[1]
        data_pagamento = conta_recorrente[2]
        data_boleto = datetime.strptime(data_pagamento, "%d/%m/%Y").strftime("%Y-%m-%d")
        nova_fatura = Fatura(
                        whatsapp_usuario=numero_whatsapp,
                        emissor=dados_fatura['emissor'],
                        valor=dados_fatura['valor'],
                        data_vencimento=data_dt.date()
                    )
        db.session.add(nova_fatura)
        db.session.commit()
        


    # 2. Fluxo de Baixa de Pagamento ("paguei empresa")
    elif incoming_msg.startswith("paguei"):
        emissor_pesquisa = incoming_msg.replace("paguei", "").strip()
        
        if not emissor_pesquisa:
            msg.body("Por favor, informe o nome da empresa. Exemplo: *paguei nubank*")
        else:
            # Busca a fatura pendente usando a classe Fatura com a letra maiúscula correta
            fatura_encontrada = Fatura.query.filter_by(
                whatsapp_usuario=numero_whatsapp,
                status_pago=False
            ).filter(Fatura.emissor.ilike(f"%{emissor_pesquisa}%")).first()

            if fatura_encontrada:
                fatura_encontrada.status_pago = True
                db.session.commit()
                msg.body(f"✅ Feito! Marquei a fatura da *{fatura_encontrada.emissor}* no valor de R$ {fatura_encontrada.valor:.2f} como paga.")
            else:
                msg.body(f"Não encontrei nenhuma fatura pendente para *{emissor_pesquisa}*.")
        
        responded = True

    # 3. Fluxo de recebimento de arquivos (Mídia)
    elif num_media > 0:
        tipo_midia = request.values.get('MediaContentType0', '')
        url_midia = request.values.get('MediaUrl0', '')

        if tipo_midia == 'application/pdf':
            texto_extraido = extrair_texto_pdf_da_url(url_midia)
            
            if texto_extraido == "pdf_imagem":
                msg.body("Recebi seu PDF, mas ele parece ser uma foto ou imagem escaneada. Por favor, envie o PDF digital original.")
                
            elif texto_extraido:
                dados_fatura = analisar_fatura_com_gemini(texto_extraido)
                
                if dados_fatura and dados_fatura.get('eh_fatura', True):
                    try:
                        data_dt = datetime.strptime(dados_fatura['data_vencimento'], "%Y-%m-%d")
                        data_br = data_dt.strftime("%d/%m/%Y")
                    except:
                        data_br = dados_fatura['data_vencimento']
                        data_dt = datetime.now()

                    nova_fatura = Fatura(
                        whatsapp_usuario=numero_whatsapp,
                        emissor=dados_fatura['emissor'],
                        valor=dados_fatura['valor'],
                        data_vencimento=data_dt.date()
                    )
                    db.session.add(nova_fatura)
                    db.session.commit()
                    
                    resposta_whatsapp = (
                        f"🧾 *Fatura Identificada com Sucesso!*\n\n"
                        f"🏢 *Emissor:* {dados_fatura['emissor']}\n"
                        f"💰 *Valor:* R$ {dados_fatura['valor']:.2f}\n"
                        f"📅 *Vencimento:* {data_br}\n\n"
                        f"Tudo certo, já salvei no sistema e vou te lembrar!"
                    )
                    msg.body(resposta_whatsapp)
                else:
                    msg.body("Recebi o PDF, mas a inteligência artificial não identificou os dados de uma fatura válida nele.")
            else:
                msg.body("Não consegui processar seu arquivo. Certifique-se de que ele não está protegido por senha.")
            
            responded = True

    # 4. Resposta Padrão
    if not responded:
        msg.body("Ainda estou aguardando o seu PDF ou o comando de pagamento! Digite *ajuda* para ver o que posso fazer.")

    return str(resp)


if __name__ == '__main__':
    app.run(port=5000)
