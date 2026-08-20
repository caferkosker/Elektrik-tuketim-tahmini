import time
from pathlib import Path
from dotenv import load_dotenv
import pandas as pd
import requests


load_dotenv()

BASLANGIC_TARIHI = "2023-01-01"
BITIS_TARIHI = "2026-08-18"

CIKTI_KLASORU = Path("data")
DATASET_YOLU = CIKTI_KLASORU / "dataset.csv"
HAM_VERI_YOLU = CIKTI_KLASORU / "ham_veri.csv"


SEHIRLER = {
    "istanbul":  {"lat": 41.01, "lon": 28.98, "agirlik": 0.35},
    "ankara":    {"lat": 39.93, "lon": 32.86, "agirlik": 0.15},
    "izmir":     {"lat": 38.42, "lon": 27.14, "agirlik": 0.12},
    "bursa":     {"lat": 40.18, "lon": 29.06, "agirlik": 0.10},
    "antalya":   {"lat": 36.90, "lon": 30.71, "agirlik": 0.08},
    "adana":     {"lat": 37.00, "lon": 35.32, "agirlik": 0.08},
    "konya":     {"lat": 37.87, "lon": 32.48, "agirlik": 0.06},
    "gaziantep": {"lat": 37.06, "lon": 37.38, "agirlik": 0.06},
}


KONFOR_SICAKLIGI = 18.0


# ============================================================================
# 1) EPİAŞ — saatlik tüketim + resmi yük tahmini
# ============================================================================

def epias_verisi_cek(baslangic: str, bitis: str) -> pd.DataFrame:
    from eptr2 import EPTR2
    from eptr2.composite import get_hourly_consumption_and_forecast_data

    print("=" * 70)
    print(f"[EPİAŞ] Veri çekimi başlıyor: {baslangic} -> {bitis}")
    print("=" * 70)

    eptr = EPTR2(use_dotenv=True, recycle_tgt=True)

    araliklar = list(_aylik_araliklar(baslangic, bitis))
    toplam = len(araliklar)
    parcalar = []

    for i, (parca_bas, parca_bit) in enumerate(araliklar, start=1):
        print(f"  [{i}/{toplam}] {parca_bas} -> {parca_bit} ...", end=" ", flush=True)

        for deneme in range(3):
            try:
                df = get_hourly_consumption_and_forecast_data(
                    start_date=parca_bas,
                    end_date=parca_bit,
                    eptr=eptr,
                )
                parcalar.append(df)
                print(f"OK ({len(df)} satır)")
                break
            except Exception as e:
                if deneme < 2:
                    print(f"hata, tekrar deneniyor...", end=" ", flush=True)
                    time.sleep(5)
                else:
                    print(f"BAŞARISIZ ({type(e).__name__}) - atlanıyor")

        time.sleep(1)  # API'yi yormamak için

    if not parcalar:
        raise RuntimeError(
            "Hiç EPİAŞ verisi çekilemedi. .env dosyasındaki kullanıcı adı/şifreyi kontrol et."
        )

    df = pd.concat(parcalar, ignore_index=True)
    df = df.drop_duplicates(subset=["dt"]).sort_values("dt").reset_index(drop=True)

    # Sadece ihtiyacımız olan sütunlar, Türkçe isimlerle
    df = df.rename(columns={
        "dt": "tarih_saat",
        "consumption": "tuketim_mwh",        # HEDEF DEĞİŞKEN
        "load_plan": "epias_tahmini_mwh",    # EPİAŞ'ın resmi tahmini (kıyas için)
    })

    tutulacak = [c for c in ["tarih_saat", "tuketim_mwh", "epias_tahmini_mwh"] if c in df.columns]
    df = df[tutulacak]

    # Zaman dilimi bilgisini kaldır (Open-Meteo ile birleştirebilmek için)
    df["tarih_saat"] = pd.to_datetime(df["tarih_saat"]).dt.tz_localize(None)

    print(f"\n[EPİAŞ] Toplam {len(df)} satır çekildi.\n")
    return df


def _aylik_araliklar(baslangic: str, bitis: str):
    """Tarih aralığını aylık parçalara böler."""
    su_an = pd.Timestamp(baslangic)
    son = pd.Timestamp(bitis)
    while su_an <= son:
        ay_sonu = su_an + pd.offsets.MonthEnd(0)
        parca_bitis = min(ay_sonu, son)
        yield su_an.strftime("%Y-%m-%d"), parca_bitis.strftime("%Y-%m-%d")
        su_an = parca_bitis + pd.Timedelta(days=1)


# ============================================================================
# 2) Open-Meteo — saatlik hava durumu
# ============================================================================

def hava_durumu_cek(baslangic: str, bitis: str) -> pd.DataFrame:
    """
    Open-Meteo geçmiş veri API'sinden her şehir için saatlik sıcaklık, nem ve
    rüzgar hızı çeker; nüfus ağırlıklı ortalamalarını hesaplar.
    """
    print("=" * 70)
    print(f"[Open-Meteo] {len(SEHIRLER)} şehir için hava durumu çekiliyor")
    print("=" * 70)

    sehir_dfleri = {}

    for sehir, bilgi in SEHIRLER.items():
        print(f"  {sehir.capitalize():12s} ...", end=" ", flush=True)

        params = {
            "latitude": bilgi["lat"],
            "longitude": bilgi["lon"],
            "start_date": baslangic,
            "end_date": bitis,
            "hourly": "temperature_2m,relative_humidity_2m,wind_speed_10m",
            "timezone": "Europe/Istanbul",
        }

        for deneme in range(3):
            try:
                r = requests.get(
                    "https://archive-api.open-meteo.com/v1/archive",
                    params=params,
                    timeout=60,
                )
                r.raise_for_status()
                veri = r.json()["hourly"]
                break
            except Exception as e:
                if deneme < 2:
                    print("hata, tekrar...", end=" ", flush=True)
                    time.sleep(5)
                else:
                    print(f"BAŞARISIZ ({type(e).__name__}) - atlanıyor")
                    veri = None
        if veri is None:
            continue

        df = pd.DataFrame({
            "tarih_saat": veri["time"],
            f"sicaklik_{sehir}": veri["temperature_2m"],
            f"nem_{sehir}": veri["relative_humidity_2m"],
            f"ruzgar_{sehir}": veri["wind_speed_10m"],
        })
        sehir_dfleri[sehir] = df
        print(f"OK ({len(df)} satır)")
        time.sleep(1)

    if not sehir_dfleri:
        raise RuntimeError("Hiç hava durumu verisi çekilemedi.")

    # Şehirleri birleştir
    birlesik = None
    for df in sehir_dfleri.values():
        birlesik = df if birlesik is None else birlesik.merge(df, on="tarih_saat", how="outer")

    birlesik["tarih_saat"] = pd.to_datetime(birlesik["tarih_saat"])

    # Nüfus ağırlıklı ortalamalar
    toplam_agirlik = sum(SEHIRLER[s]["agirlik"] for s in sehir_dfleri)

    for olcum in ["sicaklik", "nem", "ruzgar"]:
        birlesik[f"{olcum}_ort"] = sum(
            birlesik[f"{olcum}_{sehir}"] * (SEHIRLER[sehir]["agirlik"] / toplam_agirlik)
            for sehir in sehir_dfleri
        )

    # Ortalamalar + İstanbul/Ankara/İzmir'in ham sıcaklıkları (modele ek sinyal)
    tutulacak = ["tarih_saat", "sicaklik_ort", "nem_ort", "ruzgar_ort"]
    for sehir in ["istanbul", "ankara", "izmir"]:
        if f"sicaklik_{sehir}" in birlesik.columns:
            tutulacak.append(f"sicaklik_{sehir}")

    print(f"\n[Open-Meteo] Tamamlandı: {len(birlesik)} satır.\n")
    return birlesik[tutulacak]


def oznitelik_ekle(df: pd.DataFrame) -> pd.DataFrame:

    import holidays

    print("=" * 70)
    print("[Öznitelik] Türetilmiş sütunlar ekleniyor")
    print("=" * 70)

    df = df.sort_values("tarih_saat").reset_index(drop=True)


    df["saat"] = df["tarih_saat"].dt.hour
    df["haftanin_gunu"] = df["tarih_saat"].dt.dayofweek      # 0=Pazartesi, 6=Pazar
    df["ayin_gunu"] = df["tarih_saat"].dt.day
    df["ay"] = df["tarih_saat"].dt.month
    df["yil"] = df["tarih_saat"].dt.year
    df["yilin_gunu"] = df["tarih_saat"].dt.dayofyear
    df["hafta_sonu_mu"] = (df["haftanin_gunu"] >= 5).astype(int)


    yillar = sorted(df["yil"].unique().tolist())
    tr_tatiller = holidays.country_holidays("TR", years=yillar)
    tarihler = df["tarih_saat"].dt.date
    df["resmi_tatil_mi"] = tarihler.apply(lambda d: int(d in tr_tatiller))


    gunluk_tatil = df.groupby(tarihler)["resmi_tatil_mi"].first()
    df["tatil_oncesi_mi"] = tarihler.apply(
        lambda d: int(gunluk_tatil.get(d + pd.Timedelta(days=1).to_pytimedelta(), 0) == 1)
    )
    df["tatil_sonrasi_mi"] = tarihler.apply(
        lambda d: int(gunluk_tatil.get(d - pd.Timedelta(days=1).to_pytimedelta(), 0) == 1)
    )


    df["HDD"] = (KONFOR_SICAKLIGI - df["sicaklik_ort"]).clip(lower=0)  # ısıtma ihtiyacı
    df["CDD"] = (df["sicaklik_ort"] - KONFOR_SICAKLIGI).clip(lower=0)  # soğutma ihtiyacı
    df["sicaklik_kare"] = df["sicaklik_ort"] ** 2   # doğrusal modeller için polinom terim
    df["sicaklik_ort_24s"] = df["sicaklik_ort"].rolling(window=24, min_periods=1).mean()


    df["tuketim_lag_24"] = df["tuketim_mwh"].shift(24)      # dün aynı saat
    df["tuketim_lag_48"] = df["tuketim_mwh"].shift(48)      # 2 gün önce aynı saat
    df["tuketim_lag_168"] = df["tuketim_mwh"].shift(168)    # geçen hafta aynı gün/saat


    df["tuketim_ort_7g_ayni_saat"] = (
        df["tuketim_mwh"].shift(24).rolling(window=7 * 24, min_periods=1).mean()
    )

    df["tuketim_ort_24s"] = df["tuketim_mwh"].shift(24).rolling(window=24, min_periods=1).mean()

    print(f"[Öznitelik] Toplam sütun sayısı: {len(df.columns)}")
    print(f"[Öznitelik] Sütunlar: {', '.join(df.columns)}\n")
    return df




def main():
    CIKTI_KLASORU.mkdir(parents=True, exist_ok=True)


    epias_df = epias_verisi_cek(BASLANGIC_TARIHI, BITIS_TARIHI)


    hava_df = hava_durumu_cek(BASLANGIC_TARIHI, BITIS_TARIHI)


    print("=" * 70)
    print("[Birleştirme] EPİAŞ + hava durumu")
    print("=" * 70)
    ham = epias_df.merge(hava_df, on="tarih_saat", how="left")
    ham = ham.sort_values("tarih_saat").reset_index(drop=True)
    ham.to_csv(HAM_VERI_YOLU, index=False)
    print(f"[Birleştirme] Ham veri kaydedildi -> {HAM_VERI_YOLU}\n")


    dataset = oznitelik_ekle(ham)


    print("=" * 70)
    print("[Kontrol] Veri seti özeti")
    print("=" * 70)
    print(f"Satır sayısı      : {len(dataset)}")
    print(f"Tarih aralığı     : {dataset['tarih_saat'].min()} -> {dataset['tarih_saat'].max()}")
    print(f"Sütun sayısı      : {len(dataset.columns)}")

    eksikler = dataset.isna().sum()
    eksikler = eksikler[eksikler > 0]
    if len(eksikler) > 0:
        print("\nEksik değer içeren sütunlar:")
        for sutun, adet in eksikler.items():
            oran = 100 * adet / len(dataset)
            print(f"  {sutun:28s} {adet:6d} ({oran:.2f}%)")
        print("\nNOT: lag sütunlarındaki eksikler normaldir (ilk 168 saat).")
        print("     Modelleme aşamasında bu ilk satırlar düşürülecek.")
    else:
        print("\nEksik değer yok.")


    dataset.to_csv(DATASET_YOLU, index=False)
    print(f"\n{'=' * 70}")
    print(f"[TAMAMLANDI] Veri seti kaydedildi -> {DATASET_YOLU}")
    print("=" * 70)
    print("\nİlk 5 satır:\n")
    print(dataset.head())


if __name__ == "__main__":
    main()