// Transport only. DSView receives one bit plane per channel, LSB first.
// No protocol knowledge, expected values or verdicts.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <libsigrokdecode.h>

static void annotation(struct srd_proto_data *data, void *unused)
{
    struct srd_proto_data_annotation *a = data->data;
    printf("%" G_GUINT64_FORMAT "\t%" G_GUINT64_FORMAT "\t%d",
           data->start_sample, data->end_sample, a->ann_class);
    for (char **text = a->ann_text; text && *text; ++text) {
        char *escaped = g_strescape(*text, NULL);
        printf("\t%s", escaped);
        g_free(escaped);
    }
    putchar('\n');
}

#define CHECK(call) do { if ((call) != SRD_OK || error) { \
    fprintf(stderr, "%s failed: %s\n", #call, error ? error : "DSView error"); \
    return 1; } } while (0)

int main(int argc, char **argv)
{
    if (argc != 4 && argc != 5) {
        fprintf(stderr, "usage: capture4 DECODER_DIR MODULE ID [RATE_HZ < samples.bin]\n");
        return 2;
    }
    char *error = NULL;
    struct srd_session *session;
    CHECK(srd_init(argv[1]));
    CHECK(srd_decoder_load(argv[2]));
    CHECK(srd_session_new(&session));
    GHashTable *defaults = g_hash_table_new(g_str_hash, g_str_equal);
    struct srd_decoder_inst *inst = srd_inst_new(session, argv[3], defaults);
    g_hash_table_destroy(defaults);
    if (!inst || inst->dec_num_channels < 1 || inst->dec_num_channels > 8)
        return 1;
    int channels = inst->dec_num_channels;
    if (argc == 4) {
        printf("Loaded %s (%d channels)\n", argv[3], channels);
    } else {
        char *end;
        long rate = strtol(argv[4], &end, 10);
        if (*end || rate <= 0)
            return 2;
        CHECK(srd_session_metadata_set(session, SRD_CONF_SAMPLERATE,
                                       g_variant_new_uint64(rate)));
        CHECK(srd_pd_output_callback_add(session, SRD_OUTPUT_ANN, annotation, NULL));
        CHECK(srd_session_start(session, &error));
        unsigned char samples[65536], plane[8][sizeof(samples) / 8];
        const uint8_t *inputs[8];
        uint8_t constants[8] = {0};
        uint64_t offset = 0;
        size_t n;
        while ((n = fread(samples, 1, sizeof(samples), stdin))) {
            for (int c = 0; c < channels; c++) {
                inputs[c] = plane[c];
                memset(plane[c], 0, sizeof(plane[c]));
                for (size_t i = 0; i < n; i++)
                    plane[c][i / 8] |= ((samples[i] >> c) & 1) << (i % 8);
            }
            CHECK(srd_session_send(session, offset, offset + n, inputs, constants, n, &error));
            offset += n;
        }
        if (!offset || ferror(stdin))
            return 2;
        CHECK(srd_session_end(session, &error));
    }
    CHECK(srd_session_destroy(session));
    CHECK(srd_exit());
    return fflush(stdout) || ferror(stdout);
}
