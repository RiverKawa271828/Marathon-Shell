/* A missing ModemManager object cannot prove that the modem has no calls.
 * Ask VOICE on the M2381 modem's QRTR node directly. Never print numbers. */
#include <libqmi-glib.h>
#include <libqrtr-glib.h>

static GMainLoop *loop;
static QrtrBus *bus;
static QmiDevice *device;
static QmiClient *client;
static gboolean idle;

static void calls_ready(GObject *source, GAsyncResult *result, gpointer data)
{
    QmiMessageVoiceGetAllCallInfoOutput *reply;
    GArray *calls = NULL;

    reply = qmi_client_voice_get_all_call_info_finish(QMI_CLIENT_VOICE(source), result, NULL);
    if (reply) {
        idle = qmi_message_voice_get_all_call_info_output_get_result(reply, NULL) &&
               qmi_message_voice_get_all_call_info_output_get_call_information(reply, &calls, NULL) &&
               calls && calls->len == 0;
        qmi_message_voice_get_all_call_info_output_unref(reply);
    }
    g_main_loop_quit(loop);
}

static void client_ready(GObject *source, GAsyncResult *result, gpointer data)
{
    client = qmi_device_allocate_client_finish(device, result, NULL);
    if (!client) {
        g_main_loop_quit(loop);
        return;
    }
    qmi_client_voice_get_all_call_info(QMI_CLIENT_VOICE(client), NULL, 2, NULL, calls_ready, NULL);
}

static void opened(GObject *source, GAsyncResult *result, gpointer data)
{
    if (!qmi_device_open_finish(device, result, NULL)) {
        g_main_loop_quit(loop);
        return;
    }
    qmi_device_allocate_client(device, QMI_SERVICE_VOICE, QMI_CID_NONE, 2, NULL, client_ready, NULL);
}

static void device_ready(GObject *source, GAsyncResult *result, gpointer data)
{
    device = qmi_device_new_from_node_finish(result, NULL);
    if (!device) {
        g_main_loop_quit(loop);
        return;
    }
    qmi_device_open(device, QMI_DEVICE_OPEN_FLAGS_NONE, 2, NULL, opened, NULL);
}

static void bus_ready(GObject *source, GAsyncResult *result, gpointer data)
{
    bus = qrtr_bus_new_finish(result, NULL);
    QrtrNode *node = bus ? qrtr_bus_peek_node(bus, 0) : NULL;
    if (!node) {
        g_main_loop_quit(loop);
        return;
    }
    qmi_device_new_from_node(node, NULL, device_ready, NULL);
}

int main(void)
{
    loop = g_main_loop_new(NULL, FALSE);
    qrtr_bus_new(500, NULL, bus_ready, NULL);
    g_main_loop_run(loop);
    if (client)
        qmi_device_release_client(device, client, QMI_DEVICE_RELEASE_CLIENT_FLAGS_NONE,
                                  1, NULL, NULL, NULL);
    g_clear_object(&client);
    g_clear_object(&device);
    g_clear_object(&bus);
    g_main_loop_unref(loop);
    return idle ? 0 : 1;
}
