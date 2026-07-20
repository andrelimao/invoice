from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

db = SQLAlchemy()

# MODELO DO BANCO DE DADOS
class Fatura(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    whatsapp_usuario = db.Column(db.String(30), nullable=False)
    emissor = db.Column(db.String(100), nullable=False)
    valor = db.Column(db.Float, nullable=False)
    data_vencimento = db.Column(db.Date, nullable=False)
    status_pago = db.Column(db.Boolean, default=False)
    @property
    def dias_restantes(self):
        dia_atual = datetime.now().date()
        return (self.data_vencimento - dia_atual).days
