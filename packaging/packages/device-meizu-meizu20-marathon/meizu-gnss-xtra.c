/* meizu-gnss-xtra.c - inject Qualcomm XTRA predicted orbits into the modem LOC
 * engine. AGPS priming only: no location session is started here; ModemManager
 * (with downstream AFW/NMEA-less support) owns the actual GNSS session.
 *
 * The engine is AFW-gated: the injection client must register as an
 * Android-framework client first, otherwise requests are rejected.
 *
 * Usage: meizu-gnss-xtra [--xtra=FILE]
 */
#define _GNU_SOURCE
#include <libqmi-glib.h>
#include <libqrtr-glib.h>
#include <gio/gio.h>

enum { XTRA_PART_SIZE = 900 };

static GMainLoop *loop;
static QmiDevice *device;
static QmiClientLoc *loc;
static GArray *xtra;
static guint off, part, parts;
static guint timeout_id;
static gboolean part_response, part_indication, injected;

static void inject_one (void);

static gboolean
on_timeout (gpointer user_data)
{
    timeout_id = 0;
    g_printerr ("timeout\n");
    g_main_loop_quit (loop);
    return G_SOURCE_REMOVE;
}

static void
advance_part (void)
{
    if (!part_response || !part_indication || injected)
        return;
    g_print ("XTRA part %u/%u confirmed\n", part, parts);
    if (off < xtra->len)
        inject_one ();
    else {
        injected = TRUE;
        g_print ("XTRA injection complete (%u bytes)\n", xtra->len);
        g_main_loop_quit (loop);
    }
}

static void
inject_ready (GObject *src, GAsyncResult *res, gpointer user_data)
{
    g_autoptr(GError) error = NULL;
    QmiMessageLocInjectXtraDataOutput *output;

    output = qmi_client_loc_inject_xtra_data_finish (QMI_CLIENT_LOC (src), res, &error);
    part_response = output && qmi_message_loc_inject_xtra_data_output_get_result (output, &error);
    if (output)
        qmi_message_loc_inject_xtra_data_output_unref (output);
    if (!part_response) {
        g_printerr ("inject part %u/%u request failed: %s\n", part, parts,
                    error ? error->message : "?");
        g_main_loop_quit (loop);
        return;
    }
    advance_part ();
}

static void
inject_indication (QmiClientLoc *client, QmiIndicationLocInjectXtraDataOutput *output,
                   gpointer user_data)
{
    QmiLocIndicationStatus status;
    guint16 number = 0;

    qmi_indication_loc_inject_xtra_data_output_get_part_number (output, &number, NULL);
    /* The last request can succeed while the firmware rejects the whole file.
     * On rejection the firmware may report a different part number. */
    if (!qmi_indication_loc_inject_xtra_data_output_get_indication_status (output, &status, NULL)) {
        g_printerr ("inject part %u/%u indication lacks status\n", part, parts);
        g_main_loop_quit (loop);
        return;
    }
    if (status != QMI_LOC_INDICATION_STATUS_SUCCESS) {
        g_printerr ("inject part %u/%u indication failed (reported part %u, status %u)\n",
                    part, parts, number, status);
        g_main_loop_quit (loop);
        return;
    }
    if (number == part) {
        part_indication = TRUE;
        advance_part ();
    }
}

static void
inject_one (void)
{
    guint len = MIN (XTRA_PART_SIZE, xtra->len - off);
    QmiMessageLocInjectXtraDataInput *in;
    GArray *chunk;

    part++;
    part_response = FALSE;
    part_indication = FALSE;
    chunk = g_array_new (FALSE, FALSE, 1);
    g_array_append_vals (chunk, xtra->data + off, len);
    in = qmi_message_loc_inject_xtra_data_input_new ();
    qmi_message_loc_inject_xtra_data_input_set_total_size (in, xtra->len, NULL);
    qmi_message_loc_inject_xtra_data_input_set_total_parts (in, parts, NULL);
    qmi_message_loc_inject_xtra_data_input_set_part_number (in, part, NULL);
    qmi_message_loc_inject_xtra_data_input_set_part_data (in, chunk, NULL);
    off += len;
    qmi_client_loc_inject_xtra_data (loc, in, 30, NULL, inject_ready, NULL);
    qmi_message_loc_inject_xtra_data_input_unref (in);
    g_array_unref (chunk);
}

static void
register_ready (GObject *src, GAsyncResult *res, gpointer user_data)
{
    GError *error = NULL;
    QmiMessageLocRegisterEventsOutput *output;
    gboolean ok;

    output = qmi_client_loc_register_events_finish (QMI_CLIENT_LOC (src), res, &error);
    ok = output && qmi_message_loc_register_events_output_get_result (output, &error);
    if (output)
        qmi_message_loc_register_events_output_unref (output);
    if (!ok) {
        g_printerr ("register events failed: %s\n", error ? error->message : "?");
        g_clear_error (&error);
        g_main_loop_quit (loop);
        return;
    }
    g_print ("registered as AFW client\n");
    parts = (xtra->len + XTRA_PART_SIZE - 1) / XTRA_PART_SIZE;
    inject_one ();
}

static void
lock_ready (GObject *src, GAsyncResult *res, gpointer user_data)
{
    GError *error = NULL;
    QmiMessageLocRegisterEventsInput *in;
    guint64 mask = QMI_LOC_EVENT_REGISTRATION_FLAG_POSITION_REPORT |
                   QMI_LOC_EVENT_REGISTRATION_FLAG_INJECT_TIME_REQUEST |
                   QMI_LOC_EVENT_REGISTRATION_FLAG_INJECT_POSITION_REQUEST;

    if (!qmi_client_loc_set_engine_lock_finish (QMI_CLIENT_LOC (src), res, &error)) {
        g_printerr ("warning: set engine lock: %s\n", error ? error->message : "?");
        g_clear_error (&error);
    }
    in = qmi_message_loc_register_events_input_new ();
    qmi_message_loc_register_events_input_set_event_registration_mask (in, mask, NULL);
    qmi_message_loc_register_events_input_set_client_string_id (in, "MHAL", NULL);
    qmi_message_loc_register_events_input_set_client_type (in, QMI_LOC_CLIENT_TYPE_AFW, NULL);
    qmi_client_loc_register_events (loc, in, 10, NULL, register_ready, NULL);
    qmi_message_loc_register_events_input_unref (in);
}

static void
client_allocated (GObject *src, GAsyncResult *res, gpointer user_data)
{
    GError *error = NULL;
    QmiClient *client = qmi_device_allocate_client_finish (QMI_DEVICE (src), res, &error);
    QmiMessageLocSetEngineLockInput *in;

    if (!client) {
        g_printerr ("allocate LOC client failed: %s\n", error ? error->message : "?");
        g_main_loop_quit (loop);
        return;
    }
    loc = QMI_CLIENT_LOC (client);
    g_signal_connect (loc, "inject-xtra-data", G_CALLBACK (inject_indication), NULL);
    in = qmi_message_loc_set_engine_lock_input_new ();
    qmi_message_loc_set_engine_lock_input_set_lock_type (in, QMI_LOC_LOCK_TYPE_NONE, NULL);
    qmi_client_loc_set_engine_lock (loc, in, 10, NULL, lock_ready, NULL);
    qmi_message_loc_set_engine_lock_input_unref (in);
}

static void
device_open_ready (GObject *src, GAsyncResult *res, gpointer user_data)
{
    GError *error = NULL;
    if (!qmi_device_open_finish (QMI_DEVICE (src), res, &error)) {
        g_printerr ("open QMI device failed: %s\n", error ? error->message : "?");
        g_main_loop_quit (loop);
        return;
    }
    qmi_device_allocate_client (device, QMI_SERVICE_LOC, 0, 10, NULL, client_allocated, NULL);
}

static void
device_new_ready (GObject *src, GAsyncResult *res, gpointer user_data)
{
    GError *error = NULL;
    device = qmi_device_new_from_node_finish (res, &error);
    if (!device) {
        g_printerr ("create QMI device failed: %s\n", error ? error->message : "?");
        g_main_loop_quit (loop);
        return;
    }
    qmi_device_open (device, QMI_DEVICE_OPEN_FLAGS_NONE, 10, NULL, device_open_ready, NULL);
}

static void
bus_ready (GObject *src, GAsyncResult *res, gpointer user_data)
{
    GError *error = NULL;
    QrtrBus *bus = qrtr_bus_new_finish (res, &error);
    QrtrNode *node;

    if (!bus) {
        g_printerr ("create QRTR bus failed: %s\n", error ? error->message : "?");
        g_main_loop_quit (loop);
        return;
    }
    node = qrtr_bus_peek_node (bus, 0);
    if (!node) {
        g_printerr ("QRTR node 0 not found\n");
        g_main_loop_quit (loop);
        return;
    }
    qmi_device_new_from_node (node, NULL, device_new_ready, NULL);
}

int
main (int argc, char **argv)
{
    const char *path = "/var/lib/meizu-gnss/xtra3grcej.bin";
    gchar *data = NULL;
    gsize len = 0;
    int i;

    for (i = 1; i < argc; i++)
        if (g_str_has_prefix (argv[i], "--xtra="))
            path = argv[i] + 7;

    if (!g_file_get_contents (path, &data, &len, NULL) || !len) {
        g_printerr ("no XTRA data at %s\n", path);
        return 1;
    }
    if (len > (gsize) G_MAXUINT16 * XTRA_PART_SIZE) {
        g_printerr ("XTRA input too large: %zu bytes\n", len);
        g_free (data);
        return 1;
    }
    xtra = g_array_new (FALSE, FALSE, 1);
    g_array_append_vals (xtra, data, len);
    g_free (data);
    g_print ("XTRA %s: %zu bytes\n", path, len);

    loop = g_main_loop_new (NULL, FALSE);
    timeout_id = g_timeout_add_seconds (120, on_timeout, NULL);
    qrtr_bus_new (1000, NULL, bus_ready, NULL);
    g_main_loop_run (loop);
    if (timeout_id)
        g_source_remove (timeout_id);
    if (loc) {
        qmi_device_release_client (device, QMI_CLIENT (loc),
                                   QMI_DEVICE_RELEASE_CLIENT_FLAGS_NONE, 5, NULL, NULL, NULL);
    }
    return injected ? 0 : 2;
}
