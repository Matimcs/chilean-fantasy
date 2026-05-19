#!/usr/bin/env python3
"""
Script para generar un ranking de jugadores ordenado por precio (mayor a menor)
"""
import json
from pathlib import Path

def generate_ranking():
    players_dir = Path("scraper_bot/output/players")
    if not players_dir.exists():
        print(f"Directorio no existe: {players_dir}")
        return
    
    json_files = list(players_dir.glob("*.json"))
    print(f"Encontrados {len(json_files)} archivos JSON")
    
    BASE_PRICE = 200_000
    PRICE_PER_POINT = 10_000

    def calc_price(pts: int) -> int:
        """Misma fórmula que admin.bat: base + pts * 10K."""
        return max(BASE_PRICE, BASE_PRICE + pts * PRICE_PER_POINT)

    players_data = []

    for json_file in json_files:
        try:
            data = json.loads(json_file.read_text(encoding="utf-8"))
            player_id = data.get("player_id", 0)
            player_name = data.get("player_name", "Desconocido")
            pos = data.get("pos", "N/A")
            points_total = data.get("points_total", 0)
            # Recalcular precio con la fórmula correcta (ignora el valor almacenado)
            market_price_usd = calc_price(points_total)
            count = data.get("count", 0)

            players_data.append({
                "player_id": player_id,
                "player_name": player_name,
                "pos": pos,
                "points_total": points_total,
                "market_price_usd": market_price_usd,
                "matches_count": count,
            })
        except Exception as e:
            print(f"[ERROR] Error procesando {json_file.name}: {e}")
    
    # Ordenar por precio (mayor a menor)
    players_data.sort(key=lambda x: x["market_price_usd"], reverse=True)
    
    # Guardar en JSON
    output_dir = Path("scraper_bot/output")
    output_dir.mkdir(parents=True, exist_ok=True)
    ranking_file = output_dir / "players_ranking.json"
    
    ranking_data = {
        "total_players": len(players_data),
        "players": players_data
    }
    
    ranking_file.write_text(
        json.dumps(ranking_data, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )
    
    # También generar un archivo de texto legible
    ranking_txt_file = output_dir / "players_ranking.txt"
    with open(ranking_txt_file, "w", encoding="utf-8") as f:
        f.write("RANKING DE JUGADORES POR PRECIO (Mayor a Menor)\n")
        f.write("=" * 80 + "\n\n")
        f.write(f"{'#':<5} {'Nombre':<30} {'Pos':<5} {'Puntos':<8} {'Precio (USD)':<15}\n")
        f.write("-" * 80 + "\n")
        
        for idx, player in enumerate(players_data, 1):
            f.write(
                f"{idx:<5} {player['player_name']:<30} {player['pos']:<5} "
                f"{player['points_total']:<8} ${player['market_price_usd']:,}\n"
            )
    
    print(f"\n[OK] Ranking generado:")
    print(f"  - JSON: {ranking_file}")
    print(f"  - TXT: {ranking_txt_file}")
    print(f"\nTop 10 jugadores:")
    for idx, player in enumerate(players_data[:10], 1):
        print(f"  {idx}. {player['player_name']:<30} ({player['pos']}) - ${player['market_price_usd']:,} ({player['points_total']} pts)")

if __name__ == "__main__":
    generate_ranking()
