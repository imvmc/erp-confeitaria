-- Rode UMA vez no SQL Editor do Supabase.
-- 1) guarda o motivo de ajustes e perdas de estoque;
-- 2) permite registrar perdas também no estoque de insumos.
ALTER TABLE mov_estoque_insumos  ADD COLUMN IF NOT EXISTS motivo TEXT;
ALTER TABLE mov_estoque_produtos ADD COLUMN IF NOT EXISTS motivo TEXT;

ALTER TABLE mov_estoque_insumos
  DROP CONSTRAINT IF EXISTS mov_estoque_insumos_origem_check;
ALTER TABLE mov_estoque_insumos
  ADD CONSTRAINT mov_estoque_insumos_origem_check
  CHECK (origem IN ('compra','producao','ajuste','perda'));
