#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <glib-unix.h>
#include <gtk-layer-shell.h>
#include <gtk/gtk.h>
#include <stdio.h>
#include <sys/socket.h>
#include <unistd.h>

typedef struct {
    GtkWindow *window;
    guint source;
    int fd, x, y, width, height;
    gboolean locked;
} CaptionLayer;

static void apply_input(CaptionLayer *layer) {
    GdkWindow *window = gtk_widget_get_window(GTK_WIDGET(layer->window));
    if (window == NULL)
        return;
    cairo_region_t *region = layer->locked ? cairo_region_create() : NULL;
    gdk_window_input_shape_combine_region(window, region, 0, 0);
    if (region != NULL)
        cairo_region_destroy(region);
    gtk_widget_queue_draw(GTK_WIDGET(layer->window));
}

static void on_realize(GtkWidget *window, CaptionLayer *layer) {
    (void)window;
    apply_input(layer);
}

static void on_size_allocate(GtkWidget *window, GtkAllocation *allocation, CaptionLayer *layer) {
    (void)window;
    (void)allocation;
    if (layer->locked)
        apply_input(layer);
}

static void set_bounds(CaptionLayer *layer, int x, int y, int width, int height) {
    GtkWidget *window = GTK_WIDGET(layer->window);
    GdkDisplay *display = gtk_widget_get_display(window);
    GdkMonitor *monitor = gtk_layer_get_monitor(layer->window);
    GdkRectangle rect = {0};
    for (int i = 0; i < gdk_display_get_n_monitors(display); i++) {
        GdkMonitor *candidate = gdk_display_get_monitor(display, i);
        gdk_monitor_get_geometry(candidate, &rect);
        if (x + width / 2 >= rect.x && x + width / 2 < rect.x + rect.width &&
            y + height / 2 >= rect.y && y + height / 2 < rect.y + rect.height) {
            monitor = candidate;
            break;
        }
    }
    if (monitor != NULL) {
        gtk_layer_set_monitor(layer->window, monitor);
        gdk_monitor_get_geometry(monitor, &rect);
    } else {
        rect = (GdkRectangle){0};
    }
    gtk_layer_set_margin(layer->window, GTK_LAYER_SHELL_EDGE_LEFT, x - rect.x);
    gtk_layer_set_margin(layer->window, GTK_LAYER_SHELL_EDGE_TOP, y - rect.y);
    if (width != layer->width || height != layer->height) {
        gtk_widget_set_size_request(window, width, height);
        gtk_window_resize(layer->window, width, height);
    }
    layer->x = x;
    layer->y = y;
    layer->width = width;
    layer->height = height;
    gtk_widget_queue_draw(window);
}

static gboolean layer_command(int fd, GIOCondition condition, gpointer data) {
    CaptionLayer *layer = data;
    char command[96];
    if (condition & (G_IO_HUP | G_IO_ERR)) {
        layer->source = 0;
        return G_SOURCE_REMOVE;
    }
    ssize_t length = recv(fd, command, sizeof(command) - 1, MSG_DONTWAIT);
    if (length < 0 && (errno == EAGAIN || errno == EWOULDBLOCK))
        return G_SOURCE_CONTINUE;
    if (length <= 0) {
        layer->source = 0;
        return G_SOURCE_REMOVE;
    }
    command[length] = '\0';
    int x, y, width, height;
    if (sscanf(command, "B %d %d %d %d", &x, &y, &width, &height) == 4 &&
        width > 0 && height > 0) {
        set_bounds(layer, x, y, width, height);
    } else if (command[0] == 'L') {
        layer->locked = command[1] == '1';
        apply_input(layer);
    } else if (command[0] == 'S') {
        gtk_widget_show(GTK_WIDGET(layer->window));
    } else if (command[0] == '?') {
        gboolean mapped = gtk_widget_get_mapped(GTK_WIDGET(layer->window));
        width = layer->width;
        height = layer->height;
        if (mapped)
            gtk_window_get_size(layer->window, &width, &height);
        int size = snprintf(command, sizeof(command), "%d %d %d %d %d %d",
                            mapped, layer->locked, layer->x, layer->y, width, height);
        (void)send(fd, command, size, MSG_DONTWAIT | MSG_NOSIGNAL);
    }
    return G_SOURCE_CONTINUE;
}

static void free_layer(gpointer data) {
    CaptionLayer *layer = data;
    if (layer->source != 0)
        g_source_remove(layer->source);
    close(layer->fd);
    g_free(layer);
}

static GtkWidget *with_rgba_visual(GtkWidget *window) {
    GdkVisual *visual = gdk_screen_get_rgba_visual(gtk_widget_get_screen(window));
    if (visual != NULL) {
        gtk_widget_set_visual(window, visual);
        gtk_widget_set_app_paintable(window, TRUE);
    }
    const char *fd_value = g_getenv("PURIPULY_CAPTION_LAYER_FD");
    if (fd_value == NULL || !gtk_layer_is_supported())
        return window;
    int fd = (int)g_ascii_strtoll(fd_value, NULL, 10);
    g_unsetenv("PURIPULY_CAPTION_LAYER_FD");
    CaptionLayer *layer = g_new0(CaptionLayer, 1);
    layer->fd = fd;
    layer->window = GTK_WINDOW(window);
    gtk_window_set_decorated(layer->window, FALSE);
    gtk_layer_init_for_window(layer->window);
    gtk_layer_set_namespace(layer->window, "puripuly-captions");
    gtk_layer_set_layer(layer->window, GTK_LAYER_SHELL_LAYER_OVERLAY);
    gtk_layer_set_exclusive_zone(layer->window, -1);
    gtk_layer_set_anchor(layer->window, GTK_LAYER_SHELL_EDGE_LEFT, TRUE);
    gtk_layer_set_anchor(layer->window, GTK_LAYER_SHELL_EDGE_TOP, TRUE);
    g_signal_connect(window, "realize", G_CALLBACK(on_realize), layer);
    g_signal_connect_after(window, "size-allocate", G_CALLBACK(on_size_allocate), layer);
    if (layer_command(layer->fd, G_IO_IN, layer))
        layer->source = g_unix_fd_add(layer->fd, G_IO_IN | G_IO_HUP | G_IO_ERR, layer_command, layer);
    g_object_set_data_full(G_OBJECT(window), "puripuly-caption-layer", layer, free_layer);
    return window;
}

GtkWidget *gtk_window_new(GtkWindowType type) {
    GtkWidget *(*original)(GtkWindowType) = dlsym(RTLD_NEXT, "gtk_window_new");
    return with_rgba_visual(original(type));
}

GtkWidget *gtk_application_window_new(GtkApplication *application) {
    GtkWidget *(*original)(GtkApplication *) = dlsym(RTLD_NEXT, "gtk_application_window_new");
    return with_rgba_visual(original(application));
}

void gtk_window_set_titlebar(GtkWindow *window, GtkWidget *titlebar) {
    if (titlebar != NULL && g_object_get_data(G_OBJECT(window), "puripuly-caption-layer")) {
        g_object_set_data_full(G_OBJECT(window), "puripuly-caption-unused-titlebar",
                               g_object_ref_sink(titlebar), g_object_unref);
        return;
    }
    void (*original)(GtkWindow *, GtkWidget *) = dlsym(RTLD_NEXT, "gtk_window_set_titlebar");
    original(window, titlebar);
}
