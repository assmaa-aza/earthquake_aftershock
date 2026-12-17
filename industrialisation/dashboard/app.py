import altair as alt
import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="Surveillance Sismique — Interface",
    page_icon="🌍",
    layout="wide",
)

# --- Animations & styles visuels ---
st.markdown(
    """
    <style>
    @keyframes fadeSlideUp {
        0% {
            opacity: 0;
            transform: translateY(14px) scale(0.98);
        }
        100% {
            opacity: 1;
            transform: translateY(0) scale(1);
        }
    }

    @keyframes pulseAlert {
        0%, 100% {
            box-shadow: 0 0 0 0 rgba(248, 113, 113, 0.35);
        }
        50% {
            box-shadow: 0 0 18px 3px rgba(248, 113, 113, 0.22);
        }
    }

    .hero-banner {
        animation: fadeSlideUp 0.45s ease-out both;
        padding: 4px 0 6px 0;
    }

    .kpi-grid {
        display: grid;
        grid-template-columns: repeat(4, 1fr);
        gap: 16px;
        margin: 14px 0 20px 0;
    }

    .kpi-card {
        background: linear-gradient(155deg, #161d2b 0%, #0d121a 100%);
        border: 1px solid rgba(255, 255, 255, 0.09);
        border-top: 4px solid var(--accent, #38bdf8);
        border-radius: 14px;
        padding: 18px 20px;
        box-shadow: 0 8px 22px rgba(0, 0, 0, 0.32);
        animation: fadeSlideUp 0.55s cubic-bezier(0.22, 1, 0.36, 1) both;
        transition: transform 0.22s ease, border-color 0.22s ease, box-shadow 0.22s ease;
    }

    .kpi-card:nth-child(1) { animation-delay: 0.05s; }
    .kpi-card:nth-child(2) { animation-delay: 0.12s; }
    .kpi-card:nth-child(3) { animation-delay: 0.19s; }
    .kpi-card:nth-child(4) { animation-delay: 0.26s; }

    .kpi-card:hover {
        transform: translateY(-4px);
        border-color: rgba(255, 255, 255, 0.22);
        box-shadow: 0 12px 26px rgba(0, 0, 0, 0.45);
    }

    .kpi-card.alert-active {
        animation: fadeSlideUp 0.55s cubic-bezier(0.22, 1, 0.36, 1) 0.26s both,
                   pulseAlert 2.4s infinite ease-in-out;
    }

    .kpi-label {
        font-size: 0.78rem;
        font-weight: 700;
        letter-spacing: 0.06em;
        text-transform: uppercase;
        color: #94a3b8;
        margin-bottom: 8px;
    }

    .kpi-value {
        font-size: 2.15rem;
        font-weight: 800;
        line-height: 1.05;
        color: var(--accent, #f8fafc);
        margin-bottom: 8px;
    }

    .kpi-sub {
        font-size: 0.82rem;
        color: #cbd5e1;
    }

    .section-anim {
        animation: fadeSlideUp 0.65s ease-out both;
    }

    @media (max-width: 900px) {
        .kpi-grid {
            grid-template-columns: repeat(2, 1fr);
        }
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# --- En-tête ---
st.markdown(
    """
    <div class="hero-banner">
        <h1>🌍 Surveillance Sismique &amp; Risque à 24 h</h1>
        <p style="color:#94a3b8; margin-top:-6px;">
            Couche de visualisation — Données de test (USGS / prédiction répliques &le; 50 km sur 24 h)
        </p>
    </div>
    """,
    unsafe_allow_html=True,
)


@st.cache_data
def load_data(path: str) -> pd.DataFrame:
    data = pd.read_csv(path)
    if "event_time" in data.columns:
        data["event_time"] = pd.to_datetime(data["event_time"], errors="coerce")
    return data


try:
    df = load_data("sample_earthquakes.csv")
except FileNotFoundError:
    st.error("Fichier `sample_earthquakes.csv` introuvable dans le dossier courant.")
    st.stop()

# --- Barre latérale de filtres ---
st.sidebar.header("Filtres d'exploration")

if st.sidebar.button("Réinitialiser les filtres"):
    st.rerun()

risk_values = (
    sorted(df["risk_level"].dropna().unique().tolist())
    if "risk_level" in df.columns
    else []
)
mag_values = (
    sorted(df["magnitude_class"].dropna().unique().tolist())
    if "magnitude_class" in df.columns
    else []
)

selected_risks = st.sidebar.multiselect(
    "Niveau de risque",
    options=risk_values,
    default=risk_values,
)

selected_mags = st.sidebar.multiselect(
    "Classe de magnitude",
    options=mag_values,
    default=mag_values,
)

search_place = st.sidebar.text_input(
    "Rechercher une zone (`place`)",
    placeholder="Ex. Japon, Maroc, Chili...",
)

filtered_df = df.copy()
if "risk_level" in filtered_df.columns and selected_risks:
    filtered_df = filtered_df[filtered_df["risk_level"].isin(selected_risks)]
if "magnitude_class" in filtered_df.columns and selected_mags:
    filtered_df = filtered_df[filtered_df["magnitude_class"].isin(selected_mags)]
if search_place.strip() and "place" in filtered_df.columns:
    filtered_df = filtered_df[
        filtered_df["place"].str.contains(search_place.strip(), case=False, na=False)
    ]

# --- Cartes KPI animées ---
nb_events = len(filtered_df)
max_mag_str = (
    f"{filtered_df['magnitude'].max():.1f}"
    if not filtered_df.empty and "magnitude" in filtered_df.columns
    else "—"
)
avg_prob_str = (
    f"{filtered_df['probability_24h'].mean() * 100:.1f} %"
    if not filtered_df.empty and "probability_24h" in filtered_df.columns
    else "—"
)
high_risk_count = (
    int((filtered_df["risk_level"] == "Élevé").sum())
    if not filtered_df.empty and "risk_level" in filtered_df.columns
    else 0
)
alert_class = "kpi-card alert-active" if high_risk_count > 0 else "kpi-card"

st.markdown(
    f"""
    <div class="kpi-grid">
        <div class="kpi-card" style="--accent: #38bdf8;">
            <div class="kpi-label">Événements affichés</div>
            <div class="kpi-value">{nb_events}</div>
            <div class="kpi-sub">Séismes sélectionnés</div>
        </div>
        <div class="kpi-card" style="--accent: #fbbf24;">
            <div class="kpi-label">Magnitude max</div>
            <div class="kpi-value">{max_mag_str}</div>
            <div class="kpi-sub">Pic de magnitude</div>
        </div>
        <div class="kpi-card" style="--accent: #a78bfa;">
            <div class="kpi-label">Probabilité moy. (24 h)</div>
            <div class="kpi-value">{avg_prob_str}</div>
            <div class="kpi-sub">Réplique &le; 50 km · 24 h</div>
        </div>
        <div class="{alert_class}" style="--accent: #f87171;">
            <div class="kpi-label">Risque Élevé</div>
            <div class="kpi-value">{high_risk_count}</div>
            <div class="kpi-sub">Événements prioritaires</div>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

st.divider()

# --- Carte + Graphiques colorés ---
st.markdown('<div class="section-anim">', unsafe_allow_html=True)
col_map, col_charts = st.columns([1.35, 1])

with col_map:
    st.subheader("Carte des événements")
    if not filtered_df.empty and {"latitude", "longitude"}.issubset(filtered_df.columns):
        map_data = filtered_df[["latitude", "longitude"]].dropna().copy()
        color_map = {
            "Élevé": "#ef4444",
            "Modéré": "#f59e0b",
            "Faible": "#10b981",
        }
        if "risk_level" in filtered_df.columns:
            map_data["color"] = (
                filtered_df.loc[map_data.index, "risk_level"]
                .map(color_map)
                .fillna("#38bdf8")
            )
        else:
            map_data["color"] = "#38bdf8"

        if "magnitude" in filtered_df.columns:
            map_data["size"] = (
                filtered_df.loc[map_data.index, "magnitude"].clip(lower=1.0) ** 2
            ) * 4500
        else:
            map_data["size"] = 30000

        st.map(
            map_data,
            latitude="latitude",
            longitude="longitude",
            color="color",
            size="size",
            zoom=1,
            use_container_width=True,
        )
        st.caption(
            "Rouge = Risque Élevé · Orange = Modéré · Vert = Faible · Taille proportionnelle à la magnitude."
        )
    else:
        st.info("Aucune donnée géographique disponible pour ce filtre.")

with col_charts:
    st.subheader("Répartition par niveau de risque")
    if not filtered_df.empty and "risk_level" in filtered_df.columns:
        risk_counts = filtered_df["risk_level"].value_counts()
        risk_df = pd.DataFrame(
            {"risk_level": risk_counts.index, "nombre": risk_counts.values}
        )

        risk_chart = (
            alt.Chart(risk_df)
            .mark_bar(cornerRadiusTopLeft=6, cornerRadiusTopRight=6)
            .encode(
                x=alt.X("risk_level:N", title="Niveau de risque", sort="-y"),
                y=alt.Y(
                    "nombre:Q",
                    title="Nombre d'événements",
                    axis=alt.Axis(tickMinStep=1),
                ),
                color=alt.Color(
                    "risk_level:N",
                    scale=alt.Scale(
                        domain=["Élevé", "Modéré", "Faible"],
                        range=["#ef4444", "#f59e0b", "#10b981"],
                    ),
                    legend=None,
                ),
                tooltip=["risk_level", "nombre"],
            )
            .properties(height=185)
        )
        st.altair_chart(risk_chart, use_container_width=True)

    st.subheader("Répartition par classe de magnitude")
    if not filtered_df.empty and "magnitude_class" in filtered_df.columns:
        mag_counts = filtered_df["magnitude_class"].value_counts()
        mag_df = pd.DataFrame(
            {"magnitude_class": mag_counts.index, "nombre": mag_counts.values}
        )

        mag_chart = (
            alt.Chart(mag_df)
            .mark_bar(cornerRadiusTopLeft=6, cornerRadiusTopRight=6)
            .encode(
                x=alt.X("magnitude_class:N", title="Classe de magnitude", sort="-y"),
                y=alt.Y(
                    "nombre:Q",
                    title="Nombre d'événements",
                    axis=alt.Axis(tickMinStep=1),
                ),
                color=alt.Color(
                    "magnitude_class:N",
                    scale=alt.Scale(scheme="tealblues"),
                    legend=None,
                ),
                tooltip=["magnitude_class", "nombre"],
            )
            .properties(height=185)
        )
        st.altair_chart(mag_chart, use_container_width=True)

st.markdown("</div>", unsafe_allow_html=True)
st.divider()

# --- Évolution temporelle ---
st.subheader("Évolution temporelle des événements")
if not filtered_df.empty and "event_time" in filtered_df.columns:
    valid_times = filtered_df.dropna(subset=["event_time"]).copy()
    if not valid_times.empty:
        valid_times["jour"] = valid_times["event_time"].dt.floor("1D")
        daily_counts = valid_times.groupby("jour").size()
        daily_df = pd.DataFrame(
            {"jour": daily_counts.index, "evenements": daily_counts.values}
        )

        line_chart = (
            alt.Chart(daily_df)
            .mark_area(
                color="#38bdf8",
                fillOpacity=0.22,
                line={"color": "#38bdf8", "strokeWidth": 2.5},
                interpolate="monotone",
            )
            .encode(
                x=alt.X("jour:T", title="Date"),
                y=alt.Y(
                    "evenements:Q",
                    title="Événements / jour",
                    axis=alt.Axis(tickMinStep=1),
                ),
                tooltip=[
                    alt.Tooltip("jour:T", title="Date"),
                    alt.Tooltip("evenements:Q", title="Événements"),
                ],
            )
            .properties(height=210)
        )
        st.altair_chart(line_chart, use_container_width=True)

# --- Tableau détaillé ---
st.subheader("Détail des événements")
preferred_cols = [
    "event_id",
    "event_time",
    "place",
    "magnitude",
    "magnitude_class",
    "depth_km",
    "probability_24h",
    "risk_level",
    "label",
    "model_version",
]
cols_to_show = [c for c in preferred_cols if c in filtered_df.columns]

if not filtered_df.empty and cols_to_show:
    sort_col = "event_time" if "event_time" in cols_to_show else cols_to_show[0]
    table_df = filtered_df[cols_to_show].sort_values(by=sort_col, ascending=False)
    st.dataframe(
        table_df,
        use_container_width=True,
        hide_index=True,
        column_config={
            "magnitude": st.column_config.NumberColumn("Magnitude", format="%.1f"),
            "depth_km": st.column_config.NumberColumn("Profondeur (km)", format="%.1f"),
            "probability_24h": st.column_config.ProgressColumn(
                "Probabilité 24 h",
                min_value=0.0,
                max_value=1.0,
                format="%.2f",
            ),
        },
    )
else:
    st.info("Aucun événement à afficher.")