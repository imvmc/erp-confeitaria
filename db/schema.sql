-- ERP Confeitaria - schema PostgreSQL (Supabase)

CREATE TABLE clientes (
  id SERIAL PRIMARY KEY,
  nome TEXT NOT NULL,
  telefone TEXT,
  email TEXT,
  ativo BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE fornecedores (
  id SERIAL PRIMARY KEY,
  nome TEXT NOT NULL,
  telefone TEXT,
  ativo BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE insumos (
  id SERIAL PRIMARY KEY,
  nome TEXT NOT NULL,
  unidade TEXT NOT NULL CHECK (unidade IN ('kg','g','l','ml','un')),
  estoque_minimo NUMERIC(10,3) NOT NULL DEFAULT 0,
  ativo BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE produtos (
  id SERIAL PRIMARY KEY,
  nome TEXT NOT NULL,
  preco_venda NUMERIC(10,2) NOT NULL CHECK (preco_venda >= 0),
  estoque_minimo INT NOT NULL DEFAULT 0,
  ativo BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- receita: quanto de cada insumo para 1 unidade do produto
CREATE TABLE receita_itens (
  id SERIAL PRIMARY KEY,
  produto_id INT NOT NULL REFERENCES produtos(id),
  insumo_id INT NOT NULL REFERENCES insumos(id),
  quantidade NUMERIC(10,4) NOT NULL CHECK (quantidade > 0),
  UNIQUE (produto_id, insumo_id)
);

CREATE TABLE compras (
  id SERIAL PRIMARY KEY,
  fornecedor_id INT NOT NULL REFERENCES fornecedores(id),
  data_compra DATE NOT NULL DEFAULT CURRENT_DATE,
  total NUMERIC(10,2) NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'recebida'
    CHECK (status IN ('recebida','cancelada')),
  usuario_email TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE compra_itens (
  id SERIAL PRIMARY KEY,
  compra_id INT NOT NULL REFERENCES compras(id),
  insumo_id INT NOT NULL REFERENCES insumos(id),
  quantidade NUMERIC(10,3) NOT NULL CHECK (quantidade > 0),
  custo_unitario NUMERIC(10,2) NOT NULL CHECK (custo_unitario >= 0)
);

CREATE TABLE producoes (
  id SERIAL PRIMARY KEY,
  produto_id INT NOT NULL REFERENCES produtos(id),
  quantidade INT NOT NULL CHECK (quantidade > 0),
  custo_total NUMERIC(10,2) NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'concluida'
    CHECK (status IN ('concluida','cancelada')),
  usuario_email TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE vendas (
  id SERIAL PRIMARY KEY,
  cliente_id INT REFERENCES clientes(id),
  data_venda DATE NOT NULL DEFAULT CURRENT_DATE,
  forma_pagamento TEXT NOT NULL
    CHECK (forma_pagamento IN ('pix','dinheiro','cartao','fiado')),
  total NUMERIC(10,2) NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'concluida'
    CHECK (status IN ('concluida','cancelada')),
  usuario_email TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE venda_itens (
  id SERIAL PRIMARY KEY,
  venda_id INT NOT NULL REFERENCES vendas(id),
  produto_id INT NOT NULL REFERENCES produtos(id),
  quantidade INT NOT NULL CHECK (quantidade > 0),
  preco_unitario NUMERIC(10,2) NOT NULL CHECK (preco_unitario >= 0)
);

CREATE TABLE mov_estoque_insumos (
  id SERIAL PRIMARY KEY,
  insumo_id INT NOT NULL REFERENCES insumos(id),
  tipo TEXT NOT NULL CHECK (tipo IN ('entrada','saida')),
  quantidade NUMERIC(10,3) NOT NULL CHECK (quantidade > 0),
  origem TEXT NOT NULL CHECK (origem IN ('compra','producao','ajuste','perda')),
  origem_id INT,
  motivo TEXT,
  usuario_email TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE mov_estoque_produtos (
  id SERIAL PRIMARY KEY,
  produto_id INT NOT NULL REFERENCES produtos(id),
  tipo TEXT NOT NULL CHECK (tipo IN ('entrada','saida')),
  quantidade INT NOT NULL CHECK (quantidade > 0),
  origem TEXT NOT NULL CHECK (origem IN ('producao','venda','perda','ajuste')),
  origem_id INT,
  motivo TEXT,
  usuario_email TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE contas_pagar (
  id SERIAL PRIMARY KEY,
  compra_id INT NOT NULL REFERENCES compras(id),
  valor NUMERIC(10,2) NOT NULL CHECK (valor >= 0),
  vencimento DATE NOT NULL,
  status TEXT NOT NULL DEFAULT 'aberta'
    CHECK (status IN ('aberta','paga','cancelada')),
  pago_em TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE contas_receber (
  id SERIAL PRIMARY KEY,
  venda_id INT NOT NULL REFERENCES vendas(id),
  valor NUMERIC(10,2) NOT NULL CHECK (valor >= 0),
  vencimento DATE NOT NULL,
  status TEXT NOT NULL DEFAULT 'aberta'
    CHECK (status IN ('aberta','paga','cancelada')),
  recebido_em TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE log_operacoes (
  id SERIAL PRIMARY KEY,
  usuario_email TEXT NOT NULL,
  acao TEXT NOT NULL,
  detalhe TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- estoque atual (sempre calculado, nunca editado à mão)
CREATE VIEW v_estoque_insumos AS
SELECT i.id, i.nome, i.unidade, i.estoque_minimo,
  COALESCE(SUM(CASE WHEN m.tipo='entrada' THEN m.quantidade
                    ELSE -m.quantidade END), 0) AS saldo
FROM insumos i
LEFT JOIN mov_estoque_insumos m ON m.insumo_id = i.id
GROUP BY i.id;

CREATE VIEW v_estoque_produtos AS
SELECT p.id, p.nome, p.estoque_minimo,
  COALESCE(SUM(CASE WHEN m.tipo='entrada' THEN m.quantidade
                    ELSE -m.quantidade END), 0) AS saldo
FROM produtos p
LEFT JOIN mov_estoque_produtos m ON m.produto_id = p.id
GROUP BY p.id;

-- Segurança no Supabase: impede acesso pela API pública (anon key).
-- O app usa conexão direta Postgres, que não é afetada por isso.
DO $$
DECLARE t record;
BEGIN
  FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = 'public' LOOP
    EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t.tablename);
  END LOOP;
END $$;

ALTER VIEW v_estoque_insumos SET (security_invoker = true);
ALTER VIEW v_estoque_produtos SET (security_invoker = true);