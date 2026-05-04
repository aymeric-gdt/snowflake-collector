import streamlit as st
import snowflake.connector
import re
import os
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

st.set_page_config(
    page_title="Snowflake Procedures Collector",
    page_icon="❄️",
    layout="wide",
    initial_sidebar_state="collapsed"
)

# Custom CSS for modern dark theme
st.markdown("""
<style>
    .stApp {
        background: linear-gradient(135deg, #0f0f23 0%, #1a1a2e 100%);
    }
    .main-header {
        font-size: 2.5rem;
        font-weight: 700;
        color: #4cc9f0;
        text-align: center;
        margin-bottom: 0.5rem;
    }
    .sub-header {
        font-size: 1rem;
        color: #7b8c9e;
        text-align: center;
        margin-bottom: 2rem;
    }
    .metric-card {
        background: rgba(76, 201, 240, 0.1);
        border: 1px solid rgba(76, 201, 240, 0.3);
        border-radius: 12px;
        padding: 1.5rem;
        text-align: center;
    }
    .status-connected {
        color: #4ade80;
        font-weight: 600;
    }
    .status-disconnected {
        color: #f87171;
        font-weight: 600;
    }
    div[data-testid="stExpander"] {
        background: rgba(255, 255, 255, 0.03);
        border: 1px solid rgba(255, 255, 255, 0.1);
        border-radius: 12px;
    }
    .procedure-item {
        padding: 0.5rem 1rem;
        margin: 0.25rem 0;
        background: rgba(76, 201, 240, 0.05);
        border-left: 3px solid #4cc9f0;
        border-radius: 0 8px 8px 0;
    }
    .success-box {
        background: rgba(74, 222, 128, 0.15);
        border: 1px solid rgba(74, 222, 128, 0.4);
        border-radius: 8px;
        padding: 1rem;
        color: #4ade80;
    }
    .error-box {
        background: rgba(248, 113, 113, 0.15);
        border: 1px solid rgba(248, 113, 113, 0.4);
        border-radius: 8px;
        padding: 1rem;
        color: #f87171;
    }
    .info-box {
        background: rgba(76, 201, 240, 0.1);
        border: 1px solid rgba(76, 201, 240, 0.3);
        border-radius: 8px;
        padding: 1rem;
        color: #4cc9f0;
    }
    .stButton > button {
        background: linear-gradient(135deg, #4cc9f0 0%, #3a7bd5 100%);
        color: white;
        border: none;
        border-radius: 8px;
        padding: 0.5rem 1.5rem;
        font-weight: 600;
        transition: all 0.3s ease;
    }
    .stButton > button:hover {
        background: linear-gradient(135deg, #3a7bd5 0%, #4cc9f0 100%);
        transform: translateY(-2px);
        box-shadow: 0 4px 15px rgba(76, 201, 240, 0.3);
    }
    .stButton > button:disabled {
        background: #3a3a5a;
        color: #7b8c9e;
        transform: none;
        box-shadow: none;
    }
    .sidebar .stTextInput > label,
    .sidebar .stSelectbox > label {
        color: #a0aec0;
    }
    ::-webkit-scrollbar {
        width: 8px;
    }
    ::-webkit-scrollbar-track {
        background: #1a1a2e;
    }
    ::-webkit-scrollbar-thumb {
        background: #4cc9f0;
        border-radius: 4px;
    }
</style>
""", unsafe_allow_html=True)


def init_session_state():
    """Initialize session state variables"""
    if "conn" not in st.session_state:
        st.session_state.conn = None
    if "schemas" not in st.session_state:
        st.session_state.schemas = []
    if "procedures" not in st.session_state:
        st.session_state.procedures = []
    if "selected_procedures" not in st.session_state:
        st.session_state.selected_procedures = []
    if "is_connected" not in st.session_state:
        st.session_state.is_connected = False
    if "logs" not in st.session_state:
        st.session_state.logs = []


def add_log(message: str):
    """Add a timestamped log entry"""
    timestamp = datetime.now().strftime("%H:%M:%S")
    st.session_state.logs.append(f"[{timestamp}] {message}")


@st.cache_resource
def get_env_config():
    """Load configuration from environment variables"""
    return {
        "account": os.getenv("SNOWFLAKE_ACCOUNT", ""),
        "user": os.getenv("SNOWFLAKE_USER", ""),
        "warehouse": os.getenv("SNOWFLAKE_WAREHOUSE", ""),
        "database": os.getenv("SNOWFLAKE_DATABASE", ""),
    }


def connect_to_snowflake(account: str, user: str, warehouse: str, database: str) -> bool:
    """Establish connection to Snowflake"""
    try:
        with st.spinner("Connexion à Snowflake via external browser..."):
            conn = snowflake.connector.connect(
                account=account,
                user=user,
                authenticator="externalbrowser",
                warehouse=warehouse if warehouse else None,
                database=database
            )
            st.session_state.conn = conn
            st.session_state.is_connected = True
            add_log("Connecté avec succès")
            return True
    except Exception as e:
        add_log(f"ERREUR de connexion: {str(e)}")
        return False


def disconnect_from_snowflake():
    """Close Snowflake connection"""
    if st.session_state.conn:
        st.session_state.conn.close()
        st.session_state.conn = None
        st.session_state.is_connected = False
        st.session_state.schemas = []
        st.session_state.procedures = []
        st.session_state.selected_procedures = []
        add_log("Déconnecté")


def load_schemas():
    """Load available schemas from Snowflake"""
    if not st.session_state.conn:
        return []
    try:
        cursor = st.session_state.conn.cursor()
        cursor.execute("SHOW SCHEMAS")
        schemas = [row[1] for row in cursor.fetchall()]
        cursor.close()
        st.session_state.schemas = schemas
        add_log(f"{len(schemas)} schémas trouvés")
        return schemas
    except Exception as e:
        add_log(f"ERREUR lors du chargement des schémas: {str(e)}")
        return []


def load_procedures(database: str, schema: str) -> list:
    """Load stored procedures from a schema"""
    if not st.session_state.conn:
        return []
    try:
        cursor = st.session_state.conn.cursor()
        cursor.execute(f"SHOW PROCEDURES IN SCHEMA {database}.{schema}")
        procedures = []
        for row in cursor.fetchall():
            procedures.append({
                "name": row[0],
                "arguments": row[1],
                "return_type": row[3],
                "description": row[7] if len(row) > 7 else ""
            })
        cursor.close()
        st.session_state.procedures = procedures
        add_log(f"{len(procedures)} procédures chargées")
        return procedures
    except Exception as e:
        add_log(f"ERREUR lors du chargement des procédures: {str(e)}")
        return []


def export_procedures(selected_procedures: list, database: str, schema: str, output_folder: Path, progress_callback=None):
    """Export selected procedures to files organized by prefix"""
    if not selected_procedures:
        return {"exported": 0, "folders": 0}

    output_folder.mkdir(parents=True, exist_ok=True)

    prefixes = {}
    for proc in selected_procedures:
        match = re.match(r'^([^_]+)', proc["name"])
        prefix = match.group(1) if match else "other"
        if prefix not in prefixes:
            prefixes[prefix] = []
        prefixes[prefix].append(proc)

    exported_count = 0
    for i, (prefix, procs) in enumerate(prefixes.items()):
        prefix_folder = output_folder / prefix
        prefix_folder.mkdir(parents=True, exist_ok=True)

        for proc in procs:
            file_name = f"{proc['name']}.sql"
            file_path = prefix_folder / file_name

            content = f"""-- Stored Procedure: {proc['name']}
-- Arguments: {proc['arguments']}
-- Return Type: {proc['return_type']}
-- Schema: {schema}
-- Database: {database}
-- Description: {proc['description'] or 'N/A'}

"""

            try:
                cursor = st.session_state.conn.cursor()
                cursor.execute(f"""
                    SELECT get_ddl('PROCEDURE', '{database}.{schema}.{proc['name']}', true)
                """)
                result = cursor.fetchone()
                if result and result[0]:
                    content += result[0]
                cursor.close()
            except Exception as e:
                content += f"-- Warning: Could not retrieve source code: {e}\n-- Arguments: {proc['arguments']}"

            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(content)

            exported_count += 1
            if progress_callback:
                progress_callback(exported_count)

    return {"exported": exported_count, "folders": len(prefixes)}


def render_connection_sidebar():
    """Render the connection sidebar"""
    with st.sidebar:
        st.markdown("### 🔐 Connexion Snowflake")

        env_config = get_env_config()

        account = st.text_input(
            "Account",
            value=env_config["account"],
            placeholder="your-account",
            help="Identifiant de votre compte Snowflake"
        )

        user = st.text_input(
            "Username",
            value=env_config["user"],
            placeholder="username",
            help="Nom d'utilisateur Snowflake"
        )

        warehouse = st.text_input(
            "Warehouse",
            value=env_config["warehouse"],
            placeholder="COMPUTE_WH (optionnel)",
            help="Entrepôt Snowflake à utiliser"
        )

        database = st.text_input(
            "Database",
            value=env_config["database"],
            placeholder="your_database",
            help="Base de données par défaut"
        )

        st.divider()

        col1, col2 = st.columns(2)
        with col1:
            connect_btn = st.button("Connecter", use_container_width=True, type="primary")
        with col2:
            disconnect_btn = st.button("Déconnecter", use_container_width=True)

        if connect_btn:
            if not all([account, user, database]):
                st.error("Veuillez remplir account, username et database")
            else:
                success = connect_to_snowflake(account, user, warehouse, database)
                if success:
                    load_schemas()
                    st.rerun()

        if disconnect_btn and st.session_state.is_connected:
            disconnect_from_snowflake()
            st.rerun()

        st.divider()

        if st.session_state.is_connected:
            st.markdown("### 📊 Statut")
            st.markdown('<p class="status-connected">● Connecté</p>', unsafe_allow_html=True)
            st.caption(f"Database: **{database}**")
        else:
            st.markdown("### 📊 Statut")
            st.markdown('<p class="status-disconnected">● Déconnecté</p>', unsafe_allow_html=True)

        return account, user, warehouse, database


def render_main_content(database: str):
    """Render the main content area"""
    col_header1, col_header2, col_header3 = st.columns(3)
    with col_header1:
        st.metric("Procédures", len(st.session_state.procedures))
    with col_header2:
        st.metric("Sélectionnées", len(st.session_state.selected_procedures))
    with col_header3:
        if st.session_state.is_connected:
            st.metric("Schémas", len(st.session_state.schemas))
        else:
            st.metric("Schémas", "—")

    st.divider()

    if not st.session_state.is_connected:
        st.info("👈 Veuillez vous connecter pour charger les procédures")
        return

    schema = st.selectbox(
        "Sélectionner un schéma",
        options=st.session_state.schemas,
        index=None,
        placeholder="Choisissez un schéma..."
    )

    col_load, col_refresh, col_select_all, col_clear = st.columns([1, 1, 1.5, 1.5])

    with col_load:
        load_btn = st.button("📥 Charger les procédures", use_container_width=True)

    with col_refresh:
        refresh_disabled = len(st.session_state.procedures) == 0
        st.button("🔄 Rafraîchir", use_container_width=True, disabled=refresh_disabled)

    if "schema" not in st.session_state:
        st.session_state.schema = None

    if load_btn and schema:
        st.session_state.schema = schema
        load_procedures(database, schema)
        st.rerun()

    if "schema" in st.session_state and st.session_state.schema:
        st.success(f"Schéma actif: **{st.session_state.schema}**")
        render_procedures_list()
        render_export_section(database, st.session_state.schema)


def render_procedures_list():
    """Render the procedures list with selection"""
    if not st.session_state.procedures:
        return

    st.markdown("### 📋 Procédures Stockées")

    all_selected = len(st.session_state.selected_procedures) == len(st.session_state.procedures)
    none_selected = len(st.session_state.selected_procedures) == 0

    col_select_all, col_clear = st.columns(2)
    with col_select_all:
        if st.button("✓ Tout sélectionner", use_container_width=True, disabled=all_selected):
            st.session_state.selected_procedures = st.session_state.procedures.copy()
            st.rerun()

    with col_clear:
        if st.button("✗ Tout désélectionner", use_container_width=True, disabled=none_selected):
            st.session_state.selected_procedures = []
            st.rerun()

    st.divider()

    search_query = st.text_input(
        "🔍 Filtrer les procédures",
        placeholder="Rechercher par nom...",
        label_visibility="collapsed"
    )

    filtered_procedures = st.session_state.procedures
    if search_query:
        filtered_procedures = [
            p for p in st.session_state.procedures
            if search_query.lower() in p["name"].lower()
        ]

    grouped_procs = {}
    for proc in filtered_procedures:
        match = re.match(r'^([^_]+)', proc["name"])
        prefix = match.group(1) if match else "other"
        if prefix not in grouped_procs:
            grouped_procs[prefix] = []
        grouped_procs[prefix].append(proc)

    for prefix, procs in sorted(grouped_procs.items()):
        with st.expander(f"📁 {prefix} ({len(procs)})", expanded=True):
            for proc in procs:
                is_selected = proc in st.session_state.selected_procedures

                col_check, col_name, col_args, col_return = st.columns([0.5, 2, 3, 1])

                with col_check:
                    if st.checkbox("", value=is_selected, key=f"proc_{proc['name']}"):
                        if proc not in st.session_state.selected_procedures:
                            st.session_state.selected_procedures.append(proc)
                    else:
                        if proc in st.session_state.selected_procedures:
                            st.session_state.selected_procedures.remove(proc)

                with col_name:
                    st.markdown(f"**{proc['name']}**")
                with col_args:
                    st.caption(proc["arguments"])
                with col_return:
                    st.caption(f"→ {proc['return_type']}")


def render_export_section(database: str, schema: str):
    """Render the export section"""
    st.divider()
    st.markdown("### 💾 Export")

    output_folder = Path.cwd() / "procedures_output"

    col_folder, col_browse = st.columns([4, 1])
    with col_folder:
        folder_path = st.text_input(
            "Dossier de sortie",
            value=str(output_folder),
            disabled=True
        )
    with col_browse:
        custom_folder = st.text_input("Personnaliser", placeholder="Chemin...")

    if custom_folder:
        output_folder = Path(custom_folder)

    export_disabled = len(st.session_state.selected_procedures) == 0

    if st.button(f"📤 Exporter {len(st.session_state.selected_procedures)} procédures", use_container_width=True, disabled=export_disabled):
        with st.spinner("Export en cours..."):
            progress_bar = st.progress(0)
            status_text = st.empty()

            def progress_callback(count):
                progress = int(count / len(st.session_state.selected_procedures) * 100)
                progress_bar.progress(progress)
                status_text.caption(f"Export de {count}/{len(st.session_state.selected_procedures)}...")

            result = export_procedures(
                st.session_state.selected_procedures,
                database,
                schema,
                output_folder,
                progress_callback
            )

            progress_bar.progress(100)
            st.success(
                f"✅ Export terminé !\n\n"
                f"- **{result['exported']}** procédures exportées\n"
                f"- **{result['folders']}** dossiers créés dans `{output_folder}`"
            )
            add_log(f"Export terminé: {result['exported']} procédures, {result['folders']} dossiers")


def render_logs():
    """Render the logs section"""
    with st.expander("📜 Logs", expanded=False):
        if not st.session_state.logs:
            st.caption("Aucun log disponible")
        else:
            for log in st.session_state.logs[-50:]:
                st.caption(log)


def main():
    init_session_state()

    st.markdown('<p class="main-header">❄️ Snowflake Procedures Collector</p>', unsafe_allow_html=True)
    st.markdown('<p class="sub-header">Extrayez et documentez vos stored procedures Snowflake</p>', unsafe_allow_html=True)

    account, user, warehouse, database = render_connection_sidebar()
    render_main_content(database)
    render_logs()


if __name__ == "__main__":
    main()
