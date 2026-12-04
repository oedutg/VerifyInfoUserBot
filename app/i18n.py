MESSAGES = {
    "pt": {
        "help": "Verificação de perfis para grupos. /participar no grupo para aderir; /sair para excluir os dados daquele grupo. No privado: /historico, /exportar, /esquecer, /privacidade.",
        "privacy": "Registramos nome, sobrenome e username apenas em grupos habilitados nos quais você aderiu. Alterações podem ser anunciadas no próprio grupo. Retenção: {days} dias; /sair no grupo ou /esquecer no privado exclui os dados.",
        "admin": "Apenas administradores.", "usage": "Use /monitor on ou /monitor off.",
        "enabled": "Verificação habilitada. Use /participar para aderir voluntariamente. /sair exclui seus dados deste grupo.",
        "disabled": "Verificação desativada; dados do grupo excluídos.",
        "inactive": "A verificação não está habilitada neste grupo.", "joined": "Participação ativada.",
        "left": "Seus dados deste grupo foram excluídos.", "forgotten": "Seus registros foram excluídos de todos os grupos.",
        "lang": "Idioma atualizado.", "lang_usage": "Use /lang pt, en ou es.",
        "empty": "Nenhuma alteração registrada.", "private": "Use este comando no privado.",
        "change": "Alteração de perfil", "first_name": "Nome", "last_name": "Sobrenome", "username": "Username",
    },
    "en": {
        "help": "Group profile verification. /optin in a group to join; /optout to erase that group's data. In private: /history, /export, /forget, /privacy.",
        "privacy": "We record name, surname and username only in enabled groups you opt into. Changes may be announced in that group. Retention: {days} days; /optout in a group or /forget in private erases data.",
        "admin": "Administrators only.", "usage": "Use /monitor on or /monitor off.",
        "enabled": "Verification enabled. Use /optin to participate voluntarily. /optout erases your data in this group.",
        "disabled": "Verification disabled; group data erased.",
        "inactive": "Verification is not enabled in this group.", "joined": "Participation enabled.",
        "left": "Your data in this group has been erased.", "forgotten": "Your records have been erased from all groups.",
        "lang": "Language updated.", "lang_usage": "Use /lang pt, en or es.",
        "empty": "No changes recorded.", "private": "Use this command in private.",
        "change": "Profile change", "first_name": "First name", "last_name": "Last name", "username": "Username",
    },
    "es": {
        "help": "Verificación de perfiles en grupos. /optin para participar; /optout para borrar tus datos del grupo. En privado: /history, /export, /forget, /privacy.",
        "privacy": "Registramos nombre, apellido y usuario solo en grupos habilitados en los que participas voluntariamente. Los cambios pueden anunciarse en el grupo. Retención: {days} días; /optout en el grupo o /forget en privado borra los datos.",
        "admin": "Solo administradores.", "usage": "Usa /monitor on o /monitor off.",
        "enabled": "Verificación habilitada. Usa /optin para participar voluntariamente. /optout borra tus datos del grupo.",
        "disabled": "Verificación desactivada; datos del grupo borrados.",
        "inactive": "La verificación no está habilitada en este grupo.", "joined": "Participación activada.",
        "left": "Tus datos del grupo fueron borrados.", "forgotten": "Tus registros fueron borrados de todos los grupos.",
        "lang": "Idioma actualizado.", "lang_usage": "Usa /lang pt, en o es.",
        "empty": "No hay cambios registrados.", "private": "Usa este comando en privado.",
        "change": "Cambio de perfil", "first_name": "Nombre", "last_name": "Apellido", "username": "Usuario",
    }
}

def language(code):
    candidate = (code or "en").lower().split("-")[0]
    return candidate if candidate in MESSAGES else "en"

def tr(lang, key, **kwargs):
    return MESSAGES[language(lang)][key].format(**kwargs)

EXTRA = {
    "pt": dict(home="👋 Bem-vindo ao VerifyInfoUserBot!\n\nAcompanhe suas alterações de perfil nos grupos em que você aderiu ao monitoramento.", history_button="📜 Meu histórico", export_button="📄 Exportar TXT", privacy_button="🔒 Privacidade", language_button="🌐 Idioma", home_button="🏠 Início", prev="◀ Anterior", next="Próxima ▶", page="Página {page}", before="Antes", after="Depois", erase_button="🗑 Excluir meus dados", confirm="Excluir todos os seus registros? Esta ação é irreversível.", yes="Confirmar exclusão", cancel="Cancelar", settings="⚙ Configurações do grupo", alerts_on="🔔 Alertas ativados", alerts_off="🔕 Alertas desativados", status_on="Monitoramento ativo", status_off="Monitoramento desativado", mini="📱 Abrir Mini App", added="Use /settings para configurar o grupo. A participação é voluntária."),
    "en": dict(home="👋 Welcome to VerifyInfoUserBot!\n\nView your profile changes in groups where you opted in.", history_button="📜 My history", export_button="📄 Export TXT", privacy_button="🔒 Privacy", language_button="🌐 Language", home_button="🏠 Home", prev="◀ Previous", next="Next ▶", page="Page {page}", before="Before", after="After", erase_button="🗑 Delete my data", confirm="Delete all your records? This cannot be undone.", yes="Confirm deletion", cancel="Cancel", settings="⚙ Group settings", alerts_on="🔔 Alerts enabled", alerts_off="🔕 Alerts disabled", status_on="Monitoring enabled", status_off="Monitoring disabled", mini="📱 Open Mini App", added="Use /settings to configure the group. Participation is voluntary."),
    "es": dict(home="👋 ¡Bienvenido a VerifyInfoUserBot!\n\nConsulta tus cambios de perfil en los grupos donde participas voluntariamente.", history_button="📜 Mi historial", export_button="📄 Exportar TXT", privacy_button="🔒 Privacidad", language_button="🌐 Idioma", home_button="🏠 Inicio", prev="◀ Anterior", next="Siguiente ▶", page="Página {page}", before="Antes", after="Después", erase_button="🗑 Borrar mis datos", confirm="¿Borrar todos tus registros? No se puede deshacer.", yes="Confirmar borrado", cancel="Cancelar", settings="⚙ Ajustes del grupo", alerts_on="🔔 Alertas activadas", alerts_off="🔕 Alertas desactivadas", status_on="Monitoreo activo", status_off="Monitoreo desactivado", mini="📱 Abrir Mini App", added="Usa /settings para configurar el grupo. La participación es voluntaria."),
}
for code, strings in EXTRA.items():
    MESSAGES[code].update(strings)

PHOTO = {
    "pt": dict(photo="Foto de perfil",present="Foto presente",absent="Sem foto visível",updated="Foto atualizada",photo_on="Verificação opcional de foto ativada. Não armazenamos imagens, apenas um identificador técnico e o evento de mudança.",photo_off="Verificação de foto desativada; histórico de foto excluído neste grupo.",photo_usage="Use /foto on ou /foto off. É necessário aderir com /participar primeiro."),
    "en": dict(photo="Profile photo",present="Photo present",absent="No visible photo",updated="Photo updated",photo_on="Optional photo checks enabled. We store no images, only a technical fingerprint and change events.",photo_off="Photo checks disabled; photo history deleted in this group.",photo_usage="Use /photo on or /photo off. First join with /optin."),
    "es": dict(photo="Foto de perfil",present="Foto presente",absent="Sin foto visible",updated="Foto actualizada",photo_on="Verificación opcional de foto activada. No guardamos imágenes, solo una huella técnica y eventos de cambio.",photo_off="Verificación de foto desactivada; historial de fotos borrado en este grupo.",photo_usage="Usa /foto on o /foto off. Primero participa con /optin."),
}
for code,strings in PHOTO.items():
    MESSAGES[code].update(strings)
    MESSAGES[code]["privacy"] += " " + strings["photo_usage"]

def display_value(lang,field,value):
    if field=="photo" and value in {"present","absent","updated"}:
        return tr(lang,value)
    return value or "—"
