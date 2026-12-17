"""Isi database dengan data dummy untuk demo.

  python -m app.seed            # tambah data dummy (dijalankan ulang tanpa --reset = data bertambah lagi)
  python -m app.seed --reset    # hapus data dummy lama dulu, lalu isi ulang
Setoran asli (hasil /predict) TIDAK pernah dihapus oleh skrip ini.
"""
import argparse
import random
from datetime import datetime, timezone

from . import db as dbm
from .services import buat_data_dummy


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true", help="hapus setoran dummy lama sebelum mengisi")
    ap.add_argument("--seed", type=int, default=42, help="seed acak agar data bisa diulang")
    args = ap.parse_args()

    db = dbm.get_db()
    dbm.siapkan_db(db)
    warga, setoran = buat_data_dummy(random.Random(args.seed), datetime.now(timezone.utc), dbm.ambil_harga(db))
    if args.reset:
        n = db.setoran.delete_many({"mode_model": "seed"}).deleted_count
        print(f"Dihapus {n} setoran dummy lama.")
    for w in warga:
        db.warga.update_one({"id_warga": w["id_warga"]}, {"$set": w}, upsert=True)
    db.setoran.insert_many(setoran)
    print(f"Selesai: {len(warga)} warga dan {len(setoran)} setoran dummy dimasukkan ke '{db.name}'.")


if __name__ == "__main__":
    main()
