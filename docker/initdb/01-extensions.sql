-- Runs once when the database volume is first created (pgvector for the ASVS / code index, proposal 4.1).
CREATE EXTENSION IF NOT EXISTS vector;
