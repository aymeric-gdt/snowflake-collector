import sys
import os
import re
from pathlib import Path
from datetime import datetime
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QComboBox, QTextEdit,
    QProgressBar, QGroupBox, QFormLayout, QSpinBox, QCheckBox,
    QMessageBox, QFileDialog, QListWidget, QListWidgetItem,
    QProgressDialog
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QFont, QIcon
import snowflake.connector
from dotenv import load_dotenv


class SnowflakeWorker(QThread):
    progress = pyqtSignal(int)
    status = pyqtSignal(str)
    finished = pyqtSignal(list)
    error = pyqtSignal(str)

    def __init__(self, action, params):
        super().__init__()
        self.action = action
        self.params = params
        self.conn = None

    def run(self):
        try:
            if self.action == "connect":
                self._connect()
            elif self.action == "list_schemas":
                self._list_schemas()
            elif self.action == "list_procedures":
                self._list_procedures()
        except Exception as e:
            self.error.emit(str(e))

    def _connect(self):
        self.status.emit("Connexion à Snowflake via external browser...")
        self.conn = snowflake.connector.connect(
            account=self.params["account"],
            user=self.params["user"],
            authenticator="externalbrowser",
            warehouse=self.params.get("warehouse"),
            database=self.params["database"]
        )
        self.status.emit("Connecté avec succès")
        self.finished.emit([])

    def _list_schemas(self):
        self.status.emit("Récupération des schémas...")
        cursor = self.conn.cursor()
        cursor.execute("SHOW SCHEMAS")
        schemas = [row[1] for row in cursor.fetchall()]
        cursor.close()
        self.finished.emit(schemas)

    def _list_procedures(self):
        self.status.emit("Récupération des procédures stockées...")
        cursor = self.conn.cursor()
        cursor.execute(f"SHOW PROCEDURES IN SCHEMA {self.params['database']}.{self.params['schema']}")
        procedures = []
        for i, row in enumerate(cursor.fetchall()):
            self.progress.emit(int((i + 1) / cursor.rowcount * 100))
            procedures.append({
                "name": row[0],
                "arguments": row[1],
                "return_type": row[3],
                "description": row[7] if len(row) > 7 else ""
            })
        cursor.close()
        self.finished.emit(procedures)

    def get_connection(self):
        return self.conn


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.conn = None
        self.current_procedures = []
        self.output_folder = Path.cwd() / "procedures_output"
        self.init_ui()

    def init_ui(self):
        self.setWindowTitle("Snowflake Stored Procedures Collector")
        self.setMinimumSize(1000, 700)

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)

        # Connection Group
        conn_group = QGroupBox("Connexion Snowflake")
        conn_layout = QFormLayout()

        self.account_input = QLineEdit()
        self.account_input.setPlaceholderText("your-account")
        conn_layout.addRow("Account:", self.account_input)

        self.user_input = QLineEdit()
        self.user_input.setPlaceholderText("username")
        conn_layout.addRow("Username:", self.user_input)

        self.warehouse_input = QLineEdit()
        self.warehouse_input.setPlaceholderText("COMPUTE_WH (optionnel)")
        conn_layout.addRow("Warehouse:", self.warehouse_input)

        self.database_input = QLineEdit()
        self.database_input.setPlaceholderText("your_database")
        conn_layout.addRow("Database:", self.database_input)

        self.schema_combo = QComboBox()
        self.schema_combo.setEditable(True)
        conn_layout.addRow("Schema:", self.schema_combo)

        conn_btn_layout = QHBoxLayout()
        self.connect_btn = QPushButton("Connecter")
        self.connect_btn.clicked.connect(self.connect_to_snowflake)
        self.disconnect_btn = QPushButton("Déconnecter")
        self.disconnect_btn.clicked.connect(self.disconnect)
        self.disconnect_btn.setEnabled(False)
        conn_btn_layout.addWidget(self.connect_btn)
        conn_btn_layout.addWidget(self.disconnect_btn)

        conn_layout.addRow("", conn_btn_layout)
        conn_group.setLayout(conn_layout)
        main_layout.addWidget(conn_group)

        # Procedures Group
        proc_group = QGroupBox("Procédures Stockées")
        proc_layout = QVBoxLayout()

        self.procedures_list = QListWidget()
        self.procedures_list.setSelectionMode(QListWidget.SelectionMode.MultiSelection)
        proc_layout.addWidget(self.procedures_list, 1)

        # Progress and status
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        proc_layout.addWidget(self.progress_bar)

        self.status_label = QLabel("")
        proc_layout.addWidget(self.status_label)

        # Action buttons
        action_layout = QHBoxLayout()

        self.refresh_btn = QPushButton("Rafraîchir")
        self.refresh_btn.clicked.connect(self.load_procedures)
        self.refresh_btn.setEnabled(False)
        action_layout.addWidget(self.refresh_btn)

        self.select_all_btn = QPushButton("Tout sélectionner")
        self.select_all_btn.clicked.connect(self.select_all_procedures)
        self.select_all_btn.setEnabled(False)
        action_layout.addWidget(self.select_all_btn)

        self.export_btn = QPushButton("Exporter")
        self.export_btn.clicked.connect(self.export_procedures)
        self.export_btn.setEnabled(False)
        action_layout.addWidget(self.export_btn)

        proc_layout.addLayout(action_layout)
        proc_group.setLayout(proc_layout)
        main_layout.addWidget(proc_group)

        # Output folder selection
        folder_layout = QHBoxLayout()
        folder_layout.addWidget(QLabel("Dossier de sortie:"))
        self.folder_input = QLineEdit(str(self.output_folder))
        self.folder_input.setReadOnly(True)
        folder_layout.addWidget(self.folder_input, 1)
        self.browse_btn = QPushButton("Parcourir...")
        self.browse_btn.clicked.connect(self.browse_folder)
        folder_layout.addWidget(self.browse_btn)
        main_layout.addLayout(folder_layout)

        # Log area
        self.log_area = QTextEdit()
        self.log_area.setReadOnly(True)
        self.log_area.setMaximumHeight(150)
        main_layout.addWidget(QLabel("Log:"))
        main_layout.addWidget(self.log_area)

    def log(self, message):
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_area.append(f"[{timestamp}] {message}")

    def connect_to_snowflake(self):
        params = {
            "account": self.account_input.text(),
            "user": self.user_input.text(),
            "warehouse": self.warehouse_input.text() or None,
            "database": self.database_input.text()
        }

        if not all([params["account"], params["user"], params["database"]]):
            QMessageBox.warning(self, "Champs requis", "Veuillez remplir account, username et database")
            return

        self.connect_btn.setEnabled(False)
        self.log("Connexion en cours (external browser)...")

        self.worker = SnowflakeWorker("connect", params)
        self.worker.status.connect(lambda m: self.log(m))
        self.worker.finished.connect(lambda _: self.on_connected())
        self.worker.error.connect(self.on_connection_error)
        self.worker.start()

    def on_connected(self):
        self.conn = self.worker.get_connection()
        self.connect_btn.setEnabled(True)
        self.disconnect_btn.setEnabled(True)
        self.schema_combo.setEnabled(True)

        # Load schemas
        self.log("Chargement des schémas...")
        self.worker = SnowflakeWorker("list_schemas", {})
        self.worker.get_connection = lambda: self.conn
        self.worker.finished.connect(self.on_schemas_loaded)
        self.worker.error.connect(self.on_error)
        self.worker.start()

    def on_schemas_loaded(self, schemas):
        self.schema_combo.clear()
        self.schema_combo.addItems(schemas)
        self.log(f"{len(schemas)} schémas trouvés")
        self.refresh_btn.setEnabled(True)
        self.select_all_btn.setEnabled(True)

    def on_connection_error(self, error_msg):
        self.connect_btn.setEnabled(True)
        QMessageBox.critical(self, "Erreur de connexion", str(error_msg))
        self.log(f"ERREUR: {error_msg}")

    def on_error(self, error_msg):
        QMessageBox.critical(self, "Erreur", error_msg)
        self.log(f"ERREUR: {error_msg}")

    def disconnect(self):
        if self.conn:
            self.conn.close()
            self.conn = None
        self.disconnect_btn.setEnabled(False)
        self.refresh_btn.setEnabled(False)
        self.export_btn.setEnabled(False)
        self.procedures_list.clear()
        self.schema_combo.clear()
        self.log("Déconnecté")

    def load_procedures(self):
        schema = self.schema_combo.currentText()
        if not schema:
            QMessageBox.warning(self, "Schéma requis", "Veuillez sélectionner un schéma")
            return

        database = self.database_input.text()
        self.log(f"Chargement des procédures dans {database}.{schema}...")

        self.worker = SnowflakeWorker("list_procedures", {
            "database": database,
            "schema": schema
        })
        self.worker.get_connection = lambda: self.conn
        self.worker.status.connect(lambda m: self.status_label.setText(m))
        self.worker.progress.connect(self.progress_bar.setValue)
        self.worker.finished.connect(self.on_procedures_loaded)
        self.worker.error.connect(self.on_error)
        self.worker.start()

    def on_procedures_loaded(self, procedures):
        self.current_procedures = procedures
        self.procedures_list.clear()

        for proc in procedures:
            item_text = f"{proc['name']} ({proc['arguments']}) - {proc['return_type']}"
            self.procedures_list.addItem(item_text)

        self.status_label.setText(f"{len(procedures)} procédures trouvées")
        self.log(f"{len(procedures)} procédures chargées")
        self.progress_bar.setVisible(False)
        self.export_btn.setEnabled(len(procedures) > 0)

    def select_all_procedures(self):
        for i in range(self.procedures_list.count()):
            self.procedures_list.item(i).setSelected(True)

    def browse_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Sélectionner le dossier de sortie")
        if folder:
            self.output_folder = Path(folder)
            self.folder_input.setText(str(self.output_folder))

    def export_procedures(self):
        selected_items = [self.procedures_list.item(i) for i in range(self.procedures_list.count())
                         if self.procedures_list.item(i).isSelected()]

        if not selected_items:
            QMessageBox.warning(self, "Aucune sélection", "Veuillez sélectionner au moins une procédure")
            return

        self.log(f"Export de {len(selected_items)} procédures vers {self.output_folder}...")

        # Create output directory
        self.output_folder.mkdir(parents=True, exist_ok=True)

        # Group procedures by prefix
        prefixes = {}
        for i, item in enumerate(selected_items):
            proc_name = self.current_procedures[i]['name']
            match = re.match(r'^([^_]+)', proc_name)
            prefix = match.group(1) if match else 'other'
            if prefix not in prefixes:
                prefixes[prefix] = []
            prefixes[prefix].append(self.current_procedures[i])

        # Create folders and files for each prefix
        progress = QProgressDialog("Export en cours...", "Annuler", 0, len(selected_items), self)
        progress.setWindowModality(Qt.WindowModal)

        for prefix, procs in prefixes.items():
            prefix_folder = self.output_folder / prefix
            prefix_folder.mkdir(parents=True, exist_ok=True)

            for proc in procs:
                file_name = f"{proc['name']}.sql"
                file_path = prefix_folder / file_name

                # Generate SQL comment header
                content = f"""-- Stored Procedure: {proc['name']}
-- Arguments: {proc['arguments']}
-- Return Type: {proc['return_type']}
-- Schema: {self.schema_combo.currentText()}
-- Database: {self.database_input.text()}
-- Description: {proc['description'] or 'N/A'}

"""

                # Try to get the procedure source code
                try:
                    cursor = self.conn.cursor()
                    cursor.execute(f"""
                        SELECT get_ddl('PROCEDURE', '{self.database_input.text()}.{self.schema_combo.currentText()}.{proc['name']}', true)
                    """)
                    result = cursor.fetchone()
                    if result and result[0]:
                        content += result[0]
                    cursor.close()
                except Exception as e:
                    content += f"-- Warning: Could not retrieve source code: {e}\n-- Arguments: {proc['arguments']}"

                with open(file_path, 'w', encoding='utf-8') as f:
                    f.write(content)

                progress.setValue(progress.value() + 1)
                if progress.wasCanceled():
                    break

        progress.setValue(len(selected_items))
        self.log(f"Export terminé: {len(prefixes)} dossiers créés")

        QMessageBox.information(self, "Export terminé",
                               f"{len(selected_items)} procédures exportées dans {self.output_folder}\n"
                               f"Organisées en {len(prefixes)} dossiers par préfixe")


if __name__ == "__main__":
    load_dotenv()

    app = QApplication(sys.argv)
    app.setStyle("Fusion")

    window = MainWindow()
    window.show()

    sys.exit(app.exec())
