#!/usr/bin/env python3
"""
Script para listar jugadores que aún no tienen JSON generado
"""
import json
from pathlib import Path

def list_missing_players():
    try:
        from sqlalchemy import create_engine, select
        from sqlalchemy.orm import Session, sessionmaker
    except ImportError as e:
        print(f"ERROR: Faltan dependencias. Instala: pip install sqlalchemy psycopg[binary] pydantic-settings")
        print(f"Error: {e}")
        return
    
    # Obtener DATABASE_URL
    database_url = None
    backend_env = Path(__file__).parent.parent / "backend" / "env"
    if backend_env.exists():
        with open(backend_env, "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("DATABASE_URL="):
                    database_url = line.split("=", 1)[1].strip()
                    break
    
    if not database_url:
        print("ERROR: No se encontró DATABASE_URL en backend/env")
        return
    
    # Conectar a la base de datos
    try:
        engine = create_engine(database_url)
        SessionLocal = sessionmaker(bind=engine)
        session = SessionLocal()
    except Exception as e:
        print(f"ERROR: No se pudo conectar a la base de datos: {e}")
        return
    
    try:
        # Importar modelos
        import sys
        sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))
        from app.models import Scores365Player
        
        # Obtener todos los jugadores con player_url
        players = session.execute(
            select(Scores365Player).where(Scores365Player.player_url.isnot(None))
        ).scalars().all()
        
        print(f"Total de jugadores en BD: {len(players)}")
        
        # Obtener lista de JSONs existentes
        players_dir = Path("scraper_bot/output/players")
        if not players_dir.exists():
            players_dir.mkdir(parents=True, exist_ok=True)
        
        existing_json_files = list(players_dir.glob("*.json"))
        existing_player_ids = set()
        
        for json_file in existing_json_files:
            try:
                data = json.loads(json_file.read_text(encoding="utf-8"))
                player_id = data.get("player_id")
                if player_id:
                    existing_player_ids.add(player_id)
            except Exception:
                pass
        
        print(f"JSONs existentes: {len(existing_player_ids)}")
        
        # Encontrar jugadores faltantes
        missing_players = []
        for player in players:
            if player.id not in existing_player_ids:
                # Obtener posición del jugador
                pos = player.position_group or "N/A"
                
                missing_players.append({
                    "player_id": player.id,
                    "player_name": player.name,
                    "player_url": player.player_url,
                    "pos": pos,
                })
        
        print(f"Jugadores faltantes: {len(missing_players)}")
        
        # Guardar en JSON
        output_dir = Path("scraper_bot/output")
        output_dir.mkdir(parents=True, exist_ok=True)
        missing_file = output_dir / "missing_players.json"
        
        missing_data = {
            "total_missing": len(missing_players),
            "total_in_db": len(players),
            "total_existing": len(existing_player_ids),
            "players": missing_players
        }
        
        missing_file.write_text(
            json.dumps(missing_data, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )
        
        # También generar un archivo de texto legible
        missing_txt_file = output_dir / "missing_players.txt"
        with open(missing_txt_file, "w", encoding="utf-8") as f:
            f.write("JUGADORES FALTANTES (Sin JSON generado)\n")
            f.write("=" * 80 + "\n\n")
            f.write(f"Total en BD: {len(players)}\n")
            f.write(f"JSONs existentes: {len(existing_player_ids)}\n")
            f.write(f"Jugadores faltantes: {len(missing_players)}\n\n")
            f.write(f"{'#':<5} {'ID':<8} {'Nombre':<35} {'Pos':<5} {'URL'}\n")
            f.write("-" * 80 + "\n")
            
            for idx, player in enumerate(missing_players, 1):
                f.write(
                    f"{idx:<5} {player['player_id']:<8} {player['player_name']:<35} "
                    f"{player['pos']:<5} {player['player_url']}\n"
                )
        
        print(f"\n[OK] Archivos generados:")
        print(f"  - JSON: {missing_file}")
        print(f"  - TXT: {missing_txt_file}")
        print(f"\nPrimeros 10 jugadores faltantes:")
        for idx, player in enumerate(missing_players[:10], 1):
            print(f"  {idx}. {player['player_name']:<35} (ID: {player['player_id']}, Pos: {player['pos']})")
        
    finally:
        session.close()

if __name__ == "__main__":
    list_missing_players()
