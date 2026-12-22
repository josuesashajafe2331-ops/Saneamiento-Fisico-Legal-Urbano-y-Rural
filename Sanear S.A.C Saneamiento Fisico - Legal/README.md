# SANEAR S.A.C (Python + Flask)

## En tu PC (usa SQLite)
    pip install -r requirements.txt
    python app.py
Abre http://127.0.0.1:5000

## Publicar
1. Neon (neon.tech): crea un proyecto y copia la cadena de conexión (Connect).
2. GitHub: crea un repositorio y sube el CONTENIDO de esta carpeta (app.py debe quedar en la raíz).
3. Render: New > Blueprint, elige el repositorio y pega la cadena de Neon en DATABASE_URL.

## Ver los mensajes recibidos
En Neon > SQL Editor:
    SELECT * FROM mensajes_contacto ORDER BY creado DESC;
