# Fixtures de tests de recuperación

- `retrieval/bench_pairs.json`: pares fijos generados con `python -m finrag.retrieval export-bench-pairs` a partir de `smoke_queries.yaml` y el índice local (`finrag_chunks`, modo `hybrid`).
- **Origen y licencia de los extractos:** los campos `embedding_text` contienen extractos literales de textos oficiales de la Unión Europea (EUR-Lex / Cellar: Reglamento de IA 2024/1689, DORA 2022/2554 y RTS, MiCA 2023/1114 y RTS) y del Banco de España / BOE (Circular 5/2012), cuya reutilización está permitida citando la fuente oficial.
