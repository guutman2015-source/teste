import csv, os, statistics, time
from datetime import datetime, timezone
import requests

TOKENS = {
    "7GCihgDB8fe6KNjn2MYtkzZcRjQy3t9GHdC8uHYmW2hr": "POPCAT",
    "KMNo3nJsBXfcpJTVhZcXLW7RmTwTt4GVFE7suUBo9sS": "KMNO",
    "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN": "JUP",
    "4k3Dyjzvzp8eMZWUXbBCjEvwSkkk59S5iCNLY3QrkX6R": "RAY",
    "ukHH6c7mMyiWCf1b9pnWe25TSpkDDt3H5pQZgZ74J82": "BOME",
    "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263": "Bonk",
    "HZ1JovNiVvGrGNiiYvEozEVgZ58xaU3RKwX8eACQBCt3": "PYTH",
    "So11111111111111111111111111111111111111112": "SOL",  # referencia
}
FICHEIRO = "dados/historico.csv"
CAMPOS = ["Data", "Token", "Mint", "Preco_USD", "Liquidez_USD",
          "Volume_24h_USD", "Compras_24h", "Vendas_24h", "Valido", "Risco"]


def pedir(url):
    r = requests.get(url, timeout=15)
    r.raise_for_status()
    return r.json()


def mercado(mint):
    pares = [p for p in pedir(f"https://api.dexscreener.com/token-pairs/v1/solana/{mint}")
             if p.get("baseToken", {}).get("address") == mint
             and p.get("quoteToken", {}).get("symbol") in ("SOL", "USDC", "USDT")
             and float(p.get("priceUsd") or 0) > 0
             and float((p.get("liquidity") or {}).get("usd") or 0) > 0]
    if not pares:
        return None
    ref = statistics.median(float(p["priceUsd"]) for p in pares)
    pares = [p for p in pares if abs(float(p["priceUsd"]) / ref - 1) <= 0.10]
    if not pares:
        return None
    p = max(pares, key=lambda x: float(x["liquidity"]["usd"]))
    tx = (p.get("txns") or {}).get("h24") or {}
    return {"Preco_USD": float(p["priceUsd"]),
            "Liquidez_USD": float(p["liquidity"]["usd"]),
            "Volume_24h_USD": float((p.get("volume") or {}).get("h24") or 0),
            "Compras_24h": tx.get("buys", 0),
            "Vendas_24h": tx.get("sells", 0)}


def risco(mint):
    try:
        d = pedir(f"https://api.rugcheck.xyz/v1/tokens/{mint}/report")
        token = d.get("token") or {}
        if "mintAuthority" not in token or "freezeAuthority" not in token or "risks" not in d:
            return "INDETERMINADO"
        if token["mintAuthority"] or token["freezeAuthority"]:
            return "CRITICO"
        alertas = d.get("risks") or []
        if not alertas:
            return "SEM ALERTAS REPORTADOS"
        if any(str(a.get("level", "")).lower() == "danger" for a in alertas):
            return "CRITICO"
        nomes = " ".join(str(a.get("name", "")).lower() for a in alertas)
        return "ELEVADO" if "holder" in nomes or "ownership" in nomes else "MODERADO"
    except Exception as e:
        print("RugCheck falhou:", e)
        return "INDETERMINADO"


def main():
    os.makedirs("dados", exist_ok=True)
    antigos = []
    if os.path.exists(FICHEIRO):
        with open(FICHEIRO, newline="") as f:
            antigos = list(csv.DictReader(f))
    agora = datetime.now(timezone.utc).isoformat()
    novos = []
    for mint, nome in TOKENS.items():
        try:
            m = mercado(mint)
        except Exception as e:
            print(nome, "falhou:", e)
            continue
        if m is None:
            print(nome, "sem dados")
            continue
        ult = [float(x["Preco_USD"]) for x in antigos if x["Mint"] == mint][-5:]
        valido = not ult or abs(m["Preco_USD"] / statistics.median(ult) - 1) <= 0.10
        # SOL e apenas a referencia de comparacao
        r = "REFERENCIA" if nome == "SOL" else risco(mint)
        novos.append({"Data": agora, "Token": nome, "Mint": mint, **m,
                      "Valido": valido, "Risco": r})
        print(nome, m["Preco_USD"], r, "" if valido else "PRECO SUSPEITO")
        time.sleep(0.5)
    if not novos:
        raise SystemExit("Nenhum dado recolhido")
    novo_ficheiro = not os.path.exists(FICHEIRO)
    with open(FICHEIRO, "a", newline="") as f:
        w = csv.DictWriter(f, CAMPOS)
        if novo_ficheiro:
            w.writeheader()
        w.writerows(novos)
    print("Guardados:", len(novos))


if __name__ == "__main__":
    main()
