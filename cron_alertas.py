import os
from datetime import datetime
from bot import app, db  # Importa o app e o banco do seu arquivo principal
from models import Fatura
from twilio.rest import Client
from dotenv import load_dotenv

# Força o carregamento do .env usando o caminho absoluto do próprio script
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, '.env'))

def verificar_e_enviar_alertas():
    # Abre o contexto do Flask para conseguir acessar o banco de dados
    with app.app_context():
        # Busca TODAS as faturas não pagas
        faturas = Fatura.query.filter_by(status_pago=False).all()
        
        # Configura o cliente de envio da Twilio (removidas as chaves expostas por segurança)
        account_sid = os.environ.get('TWILIO_ACCOUNT_SID')
        auth_token = os.environ.get('TWILIO_AUTH_TOKEN')
        client = Client(account_sid, auth_token)
        
        # Pega a data de hoje (sem horas/minutos) para o cálculo dos dias restantes
        hoje = datetime.now().date()
        
        for fatura in faturas:
            # 🚨 CORREÇÃO CRÍTICA: Calcula dinamicamente a diferença de dias hoje
            # (Assume que fatura.data_vencimento é um objeto date ou datetime no seu models.py)
            data_vencimento = fatura.data_vencimento.date() if hasattr(fatura.data_vencimento, 'date') else fatura.data_vencimento
            dias_restantes = (data_vencimento - hoje).days
            
            # Cenário 1: Já está atrasada (dias_restantes é menor que zero)
            if dias_restantes < 0:
                dias_atraso = abs(dias_restantes)
                texto_alerta = f"🛑 *FATURA ATRASADA!*\nA sua fatura da *{fatura.emissor}* (R$ {fatura.valor:.2f}) está vencida há *{dias_atraso}* dias! Evite juros e faça o pagamento."
            
            # Cenário 2: Vence exatamente hoje
            elif dias_restantes == 0:
                texto_alerta = f"🚨 *VENCE HOJE!*\nSua fatura da *{fatura.emissor}* no valor de R$ {fatura.valor:.2f} vence hoje! Não esqueça de pagar."
            
            # Cenário 3: Vai vencer no futuro (qualquer quantidade de dias)
            else:
                texto_alerta = f"⚠️ *Lembrete de Vencimento!*\nA sua fatura da *{fatura.emissor}* (R$ {fatura.valor:.2f}) vence em {dias_restantes} dias."
                
            try:
                # Envia a mensagem pro WhatsApp do usuário que cadastrou essa fatura
                client.messages.create(
                    from_='whatsapp:+14155238886',  # Seu número Twilio Sandbox
                    body=texto_alerta,
                    to=fatura.whatsapp_usuario
                )
                print(f"✅ Alerta enviado para {fatura.whatsapp_usuario} (Dias restantes: {dias_restantes}).")
            except Exception as e:
                print(f"❌ Erro ao enviar WhatsApp para {fatura.whatsapp_usuario}: {e}")

if __name__ == '__main__':
    verificar_e_enviar_alertas()