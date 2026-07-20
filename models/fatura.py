from flask_sqlalchemy import SQLAlchemy


db = SQLAlchemy()

# MODELO DO BANCO DE DADOS
class Fatura(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    whatsapp_usuario = db.Column(db.String(30), nullable=False) # Guarda o número de quem enviou
    emissor = db.Column(db.String(100), nullable=False)
    valor = db.Column(db.Float, nullable=False)
    data_vencimento = db.Column(db.Date, nullable=False)
    status_pago = db.Column(db.Boolean, default=False)


