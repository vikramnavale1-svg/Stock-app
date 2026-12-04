import io
import os
from datetime import datetime, timedelta

import pandas as pd
import requests
import streamlit as st
import yfinance as yf

st.set_page_config(page_title="३ वाजता खरेदी – दुसऱ्या दिवशीचा निकाल", layout="wide")
st.title("३ वाजताची किंमत → दुसऱ्या दिवशी Open / Close / Volume")

FILE = "entries.csv"
URL = "https://archives.nseindia.com/content/indices/ind_nifty200list.csv"
URL_ALL = "https://archives.nseindia.com/content/equities/EQUITY_L.csv"
COLS = ["तारीख", "शेअर", "३ वाजताची किंमत"]


@st.cache_data(ttl=24 * 3600)
def load_nifty200():
    """NSE वरील सर्व शेअर (EQ series). मिळाले नाहीत तर Nifty 200."""
    h = {"User-Agent": "Mozilla/5.0"}
    try:
        r = requests.get(URL_ALL, headers=h, timeout=20)
        r.raise_for_status()
        df = pd.read_csv(io.StringIO(r.text))
        df.columns = [c.strip() for c in df.columns]
        df = df[df["SERIES"].str.strip() == "EQ"]
        df = df.rename(columns={"NAME OF COMPANY": "Company Name",
                                "SYMBOL": "Symbol"})
        return df[["Company Name", "Symbol"]]
    except Exception:
        r = requests.get(URL, headers=h, timeout=20)
        r.raise_for_status()
        df = pd.read_csv(io.StringIO(r.text))
        return df[["Company Name", "Symbol"]]


def flat(d):
    if isinstance(d.columns, pd.MultiIndex):
        d.columns = d.columns.get_level_values(0)
    return d


def price_at_3pm(sym):
    """३ वाजताची (१५:००) किंमत आणि त्या दिवसाची तारीख."""
    d = flat(yf.download(sym + ".NS", period="1d", interval="1m",
                         progress=False, auto_adjust=False))
    if d.empty:
        return None, None
    try:
        d.index = d.index.tz_convert("Asia/Kolkata")
    except Exception:
        pass
    upto = d[d.index.strftime("%H:%M") <= "15:00"]
    row = upto.iloc[-1] if not upto.empty else d.iloc[-1]
    return round(float(row["Close"]), 2), d.index[-1].date()


def next_day(sym, entry_date):
    d = flat(yf.download(sym + ".NS",
                         start=entry_date + timedelta(days=1),
                         end=entry_date + timedelta(days=10),
                         interval="1d", progress=False, auto_adjust=False))
    d = d.dropna(subset=["Close"])
    if d.empty:
        return None
    return d.index[0].date(), d.iloc[0]


def load_entries():
    if os.path.exists(FILE):
        return pd.read_csv(FILE)
    return pd.DataFrame(columns=COLS)


tab1, tab2 = st.tabs(["१) ३ वाजता नोंद करा", "२) दुसऱ्या दिवशीचा निकाल"])

# ---------- टॅब १ : नोंद ----------
with tab1:
    try:
        stocks = load_nifty200()
    except Exception:
        st.warning("NSE ची यादी मिळाली नाही. ind_nifty200list.csv अपलोड करा.")
        up = st.file_uploader("Nifty 200 CSV", type="csv")
        if not up:
            st.stop()
        stocks = pd.read_csv(up)[["Company Name", "Symbol"]]

    names = dict(zip(stocks["Symbol"], stocks["Company Name"]))
    chosen = st.multiselect(
        "३ वाजता घ्यायचे शेअर निवडा", sorted(names),
        format_func=lambda s: f"{s} – {names[s]}")

    extra = st.text_input(
        "यादीत नसलेला शेअर (NSE symbol टाका, एकापेक्षा जास्त असतील तर कॉमा द्या)",
        placeholder="उदा. DEEPAKNTR, PIIND")
    extras = [x.strip().upper().replace(".NS", "") for x in extra.split(",") if x.strip()]
    chosen = chosen + [x for x in extras if x not in chosen]

    if st.button("३ वाजताची किंमत नोंदवा", type="primary") and chosen:
        df = load_entries()
        new = []
        for s in chosen:
            p, dt = price_at_3pm(s)
            if p is None:
                st.error(f"{s}: किंमत मिळाली नाही")
                continue
            new.append({"तारीख": str(dt), "शेअर": s, "३ वाजताची किंमत": p})
        if new:
            df = pd.concat([df, pd.DataFrame(new)], ignore_index=True)
            df.to_csv(FILE, index=False)
            st.success("नोंद झाली:")
            st.dataframe(pd.DataFrame(new), hide_index=True)

    st.caption("३ वाजताच्या आधी/नंतर कधीही दाबले तरी १५:०० ची किंमत घेतली जाते.")

# ---------- टॅब २ : निकाल ----------
with tab2:
    df = load_entries()
    if df.empty:
        st.info("अजून कोणतीही नोंद नाही.")
    else:
        rows = []
        for _, e in df.iterrows():
            ed = datetime.strptime(str(e["तारीख"]), "%Y-%m-%d").date()
            res = next_day(e["शेअर"], ed)
            base = float(e["३ वाजताची किंमत"])
            r = {"खरेदी तारीख": e["तारीख"], "शेअर": e["शेअर"],
                 "३ वाजताची किंमत": base}
            if res is None:
                r["दुसरा दिवस"] = "अजून नाही"
            else:
                d2, x = res
                o, c, v = float(x["Open"]), float(x["Close"]), int(x["Volume"])
                r.update({
                    "दुसरा दिवस": str(d2),
                    "Open": round(o, 2),
                    "Open बदल ₹": round(o - base, 2),
                    "Open बदल %": round((o - base) / base * 100, 2),
                    "Close": round(c, 2),
                    "Close बदल ₹": round(c - base, 2),
                    "Close बदल %": round((c - base) / base * 100, 2),
                    "Open→Close %": round((c - o) / o * 100, 2),
                    "Volume": v,
                })
            rows.append(r)
        out = pd.DataFrame(rows)
        st.dataframe(out, use_container_width=True, hide_index=True)
        st.download_button("निकाल CSV डाउनलोड", out.to_csv(index=False),
                           "result.csv", "text/csv")
        if st.button("सर्व नोंदी पुसा"):
            os.remove(FILE)
            st.rerun()
        st.caption("Open/Close बदल = ३ वाजताच्या किमतीपेक्षा किती वाढ/घट. "
                   "Open→Close % = दुसऱ्या दिवशी Open पासून Close पर्यंत.")
