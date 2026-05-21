import os
import psycopg2
import psycopg2.extras
from dotenv import load_dotenv

load_dotenv()

STATUS_CONSULTA = (
    "agendado",
    "confirmado",
    "em_atendimento",
    "concluido",
    "faltou",
    "cancelado",
)


def get_db():
    return psycopg2.connect(
        host=os.getenv("PG_HOST", "localhost"),
        port=int(os.getenv("PG_PORT", 5432)),
        user=os.getenv("PG_USER"),
        password=os.getenv("PG_PASSWORD"),
        dbname=os.getenv("PG_DATABASE"),
    )


def init_db():
    db = get_db()
    cur = db.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS clinica_dentistas (
            id SERIAL PRIMARY KEY,
            nome VARCHAR(120) NOT NULL,
            cro VARCHAR(20),
            ativo BOOLEAN DEFAULT TRUE,
            criado_em TIMESTAMP DEFAULT NOW()
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS clinica_salas (
            id SERIAL PRIMARY KEY,
            nome VARCHAR(80) NOT NULL,
            ativo BOOLEAN DEFAULT TRUE
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS clinica_procedimentos (
            id SERIAL PRIMARY KEY,
            nome VARCHAR(120) NOT NULL,
            duracao_minutos INTEGER DEFAULT 30,
            valor_base DECIMAL(10,2) DEFAULT 0,
            ativo BOOLEAN DEFAULT TRUE
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS clinica_pacientes (
            id SERIAL PRIMARY KEY,
            telefone VARCHAR(30) UNIQUE NOT NULL,
            nome VARCHAR(200),
            cpf VARCHAR(14),
            email VARCHAR(120),
            data_nascimento DATE,
            responsavel VARCHAR(200),
            convenio VARCHAR(80),
            alergias TEXT,
            doencas_sistemicas TEXT,
            medicamentos TEXT,
            criado_em TIMESTAMP DEFAULT NOW(),
            atualizado_em TIMESTAMP DEFAULT NOW()
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS clinica_consultas (
            id SERIAL PRIMARY KEY,
            paciente_id INTEGER REFERENCES clinica_pacientes(id),
            dentista_id INTEGER REFERENCES clinica_dentistas(id),
            sala_id INTEGER REFERENCES clinica_salas(id),
            procedimento_id INTEGER REFERENCES clinica_procedimentos(id),
            inicio TIMESTAMP NOT NULL,
            fim TIMESTAMP NOT NULL,
            status VARCHAR(30) DEFAULT 'agendado',
            observacoes TEXT,
            lembrete_24h_enviado BOOLEAN DEFAULT FALSE,
            lembrete_retorno_enviado BOOLEAN DEFAULT FALSE,
            criado_em TIMESTAMP DEFAULT NOW(),
            atualizado_em TIMESTAMP DEFAULT NOW()
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS clinica_bloqueios (
            id SERIAL PRIMARY KEY,
            dentista_id INTEGER REFERENCES clinica_dentistas(id),
            sala_id INTEGER REFERENCES clinica_salas(id),
            inicio TIMESTAMP NOT NULL,
            fim TIMESTAMP NOT NULL,
            motivo VARCHAR(200),
            criado_em TIMESTAMP DEFAULT NOW()
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS clinica_prontuario_notas (
            id SERIAL PRIMARY KEY,
            paciente_id INTEGER REFERENCES clinica_pacientes(id),
            consulta_id INTEGER REFERENCES clinica_consultas(id),
            nota TEXT NOT NULL,
            criado_em TIMESTAMP DEFAULT NOW()
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS clinica_odontograma (
            id SERIAL PRIMARY KEY,
            paciente_id INTEGER REFERENCES clinica_pacientes(id),
            dente VARCHAR(10) NOT NULL,
            status VARCHAR(80) NOT NULL,
            observacao TEXT,
            atualizado_em TIMESTAMP DEFAULT NOW(),
            UNIQUE (paciente_id, dente)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS clinica_plano_tratamento (
            id SERIAL PRIMARY KEY,
            paciente_id INTEGER REFERENCES clinica_pacientes(id),
            titulo VARCHAR(200),
            etapas JSONB DEFAULT '[]',
            status VARCHAR(30) DEFAULT 'ativo',
            criado_em TIMESTAMP DEFAULT NOW()
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS clinica_pagamentos (
            id SERIAL PRIMARY KEY,
            paciente_id INTEGER REFERENCES clinica_pacientes(id),
            consulta_id INTEGER REFERENCES clinica_consultas(id),
            valor DECIMAL(10,2) NOT NULL,
            forma VARCHAR(40),
            parcelas INTEGER DEFAULT 1,
            status VARCHAR(30) DEFAULT 'pendente',
            vencimento DATE,
            pago_em TIMESTAMP,
            dentista_repasse_id INTEGER REFERENCES clinica_dentistas(id),
            criado_em TIMESTAMP DEFAULT NOW()
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS clinica_estoque (
            id SERIAL PRIMARY KEY,
            material VARCHAR(120) NOT NULL UNIQUE,
            quantidade DECIMAL(10,2) DEFAULT 0,
            unidade VARCHAR(20) DEFAULT 'un',
            estoque_minimo DECIMAL(10,2) DEFAULT 5,
            ativo BOOLEAN DEFAULT TRUE
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS clinica_estoque_mov (
            id SERIAL PRIMARY KEY,
            estoque_id INTEGER REFERENCES clinica_estoque(id),
            quantidade DECIMAL(10,2) NOT NULL,
            tipo VARCHAR(20) NOT NULL,
            procedimento_id INTEGER REFERENCES clinica_procedimentos(id),
            observacao TEXT,
            criado_em TIMESTAMP DEFAULT NOW()
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS clinica_mensagens (
            id SERIAL PRIMARY KEY,
            telefone VARCHAR(30),
            direcao VARCHAR(10),
            conteudo TEXT,
            criado_em TIMESTAMP DEFAULT NOW()
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS clinica_agendamentos (
            id SERIAL PRIMARY KEY,
            paciente_id INTEGER,
            especialidade VARCHAR(100),
            data_hora VARCHAR(50),
            status VARCHAR(30),
            criado_em TIMESTAMP DEFAULT NOW()
        )
    """)

    _seed_defaults(cur)
    db.commit()
    cur.close()
    db.close()


def _seed_defaults(cur):
    cur.execute("SELECT COUNT(*) FROM clinica_dentistas")
    if cur.fetchone()[0] > 0:
        return

    cur.execute("""
        INSERT INTO clinica_dentistas (nome, cro) VALUES
        ('Dra. Ana Silva', 'CRO-MA 12345'),
        ('Dr. Carlos Mendes', 'CRO-MA 67890')
    """)
    cur.execute("""
        INSERT INTO clinica_salas (nome) VALUES
        ('Sala 1'), ('Sala 2'), ('Sala Cirurgia')
    """)
    cur.execute("""
        INSERT INTO clinica_procedimentos (nome, duracao_minutos, valor_base) VALUES
        ('Consulta / Avaliacao', 30, 150.00),
        ('Limpeza / Profilaxia', 45, 200.00),
        ('Restauracao', 60, 280.00),
        ('Canal', 90, 450.00),
        ('Extracao', 45, 220.00),
        ('Clareamento', 60, 350.00)
    """)
    cur.execute("""
        INSERT INTO clinica_estoque (material, quantidade, estoque_minimo, unidade) VALUES
        ('Luvas descartaveis', 100, 20, 'par'),
        ('Resina composta', 15, 5, 'un'),
        ('Anestesico', 30, 10, 'tubete'),
        ('Algodao', 50, 10, 'rolo')
    """)
