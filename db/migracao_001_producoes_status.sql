-- Rode UMA vez no SQL Editor do Supabase.
-- Permite cancelar produções sem apagar o histórico.
ALTER TABLE producoes
  ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'concluida'
  CHECK (status IN ('concluida','cancelada'));
