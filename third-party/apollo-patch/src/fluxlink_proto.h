/**
 * @file fluxlink_proto.h
 * @brief Shared FluxLink Protocol v2 definitions (Apollo host & moonlight-common-c client).
 *
 * Keep this header byte-identical across third-party/apollo-patch/src and
 * third-party/moonlight-patch/src.
 */
#pragma once

#include <stddef.h>
#include <stdint.h>
#include <string.h>

#ifdef __cplusplus
extern "C" {
#endif

#define FLUX_PROTO_MAGIC       0x464Cu  /* "FL" */
#define FLUX_PROTO_V2          2u

/* Dedicated ENet control channels (all within upstream CTRL_CHANNEL_COUNT = 0x30) */
#define FLUX_CH_CTRL           0x07u    /* Reliable protocol handshake & cursor mode */
#define FLUX_CH_FEEDBACK       0x08u    /* Unreliable low-latency telemetry (200ms) */
#define FLUX_CH_CURSOR         0x09u    /* Reliable local cursor sync */

/* Encrypted control stream packet types (NVCTL_ENET_PACKET_HEADER_V2::type) */
#define FLUX_PTYPE_HELLO        0x5600u
#define FLUX_PTYPE_NET_FEEDBACK 0x5601u
#define FLUX_PTYPE_CURSOR_SHAPE 0x5602u /* Host -> Client on FLUX_CH_CURSOR, reliable */
#define FLUX_PTYPE_CURSOR_SET   0x5603u /* Host -> Client on FLUX_CH_CURSOR, reliable */
#define FLUX_PTYPE_CURSOR_WARP  0x5604u /* Host -> Client on FLUX_CH_CURSOR, reliable */
#define FLUX_PTYPE_CURSOR_MODE  0x5605u /* Client -> Host on FLUX_CH_CTRL, reliable */

/* Capability flags advertised in FLUX_HELLO */
#define FLUX_CAP_ABR           (1u << 0)
#define FLUX_CAP_PACING        (1u << 1)
#define FLUX_CAP_TX_TIME       (1u << 2)
#define FLUX_CAP_LOCAL_CURSOR  (1u << 3)

/* Feedback flags */
#define FLUX_FB_FLAG_STILL     (1u << 0)
#define FLUX_FB_FLAG_MINIMIZED (1u << 1)

/* Cursor encoding & limits */
#define FLUX_CURSOR_ENC_RAW_RGBA  0u
#define FLUX_CURSOR_ENC_RLE_RGBA  1u
#define FLUX_CURSOR_FLAG_MONO_XOR (1u << 0)
#define FLUX_CURSOR_MAX_DIM       128u
#define FLUX_CURSOR_MAX_PAYLOAD   16384u
#define FLUX_CURSOR_LRU_CAPACITY  64u

#pragma pack(push, 1)

typedef struct flux_hello_s {
    uint16_t magic;
    uint8_t  proto_ver;
    uint8_t  reserved;
    uint32_t caps;
} flux_hello_t;

typedef struct flux_net_feedback_s {
    uint16_t magic;
    uint8_t  proto_ver;
    uint8_t  flags;
    uint32_t seq;
    uint16_t rtt_ms;
    uint16_t rtt_var_ms;
    uint16_t raw_loss_permille;
    uint16_t unrecovered_frames;
    int16_t  delay_grad_ms;
    uint16_t active_sample_cnt;
    uint32_t recv_kbps;
    uint32_t reserved1;
    uint32_t reserved2;
} flux_net_feedback_t;

typedef struct flux_cursor_shape_hdr_s {
    uint64_t hash;
    uint16_t width;
    uint16_t height;
    int16_t  hot_x;
    int16_t  hot_y;
    uint8_t  visible;
    uint8_t  encoding;
    uint16_t flags;
    uint32_t payload_len;
} flux_cursor_shape_hdr_t;

typedef struct flux_cursor_set_s {
    uint64_t hash;
    uint8_t  visible;
    uint8_t  reserved[3];
} flux_cursor_set_t;

typedef struct flux_cursor_warp_s {
    uint16_t norm_x;
    uint16_t norm_y;
    uint32_t seq;
} flux_cursor_warp_t;

typedef struct flux_cursor_mode_s {
    uint8_t  local_cursor_enabled;
    uint8_t  reserved[3];
} flux_cursor_mode_t;

#pragma pack(pop)

#ifdef __cplusplus
static_assert(sizeof(flux_hello_t) == 8, "flux_hello_t must be 8 bytes");
static_assert(sizeof(flux_net_feedback_t) == 32, "flux_net_feedback_t must be 32 bytes");
static_assert(sizeof(flux_cursor_shape_hdr_t) == 24, "flux_cursor_shape_hdr_t must be 24 bytes");
static_assert(sizeof(flux_cursor_set_t) == 12, "flux_cursor_set_t must be 12 bytes");
static_assert(sizeof(flux_cursor_warp_t) == 8, "flux_cursor_warp_t must be 8 bytes");
static_assert(sizeof(flux_cursor_mode_t) == 4, "flux_cursor_mode_t must be 4 bytes");
#else
_Static_assert(sizeof(flux_hello_t) == 8, "flux_hello_t must be 8 bytes");
_Static_assert(sizeof(flux_net_feedback_t) == 32, "flux_net_feedback_t must be 32 bytes");
_Static_assert(sizeof(flux_cursor_shape_hdr_t) == 24, "flux_cursor_shape_hdr_t must be 24 bytes");
_Static_assert(sizeof(flux_cursor_set_t) == 12, "flux_cursor_set_t must be 12 bytes");
_Static_assert(sizeof(flux_cursor_warp_t) == 8, "flux_cursor_warp_t must be 8 bytes");
_Static_assert(sizeof(flux_cursor_mode_t) == 4, "flux_cursor_mode_t must be 4 bytes");
#endif

/**
 * @brief Zero-dependency RGBA32 pixel run-length encoder.
 *
 * Chunk header byte b:
 *  - (b & 0x80): repeat run of ((b & 0x7F) + 1) identical RGBA pixels (followed by 4 bytes).
 *  - !(b & 0x80): literal run of ((b & 0x7F) + 1) raw RGBA pixels (followed by count * 4 bytes).
 *
 * @return Encoded byte count, or 0 if output buffer is insufficient.
 */
static inline size_t flux_cursor_rle_encode(const uint8_t *rgba, size_t pixel_count, uint8_t *out, size_t out_cap) {
    size_t i = 0;
    size_t pos = 0;
    if (!rgba || !out) {
        return 0;
    }

    while (i < pixel_count) {
        const uint8_t *px = rgba + i * 4u;
        size_t run = 1;
        while (i + run < pixel_count && run < 128u &&
               memcmp(px, rgba + (i + run) * 4u, 4u) == 0) {
            run++;
        }

        if (run >= 2u) {
            if (pos + 5u > out_cap) {
                return 0;
            }
            out[pos++] = (uint8_t)(0x80u | (uint8_t)(run - 1u));
            memcpy(out + pos, px, 4u);
            pos += 4u;
            i += run;
        } else {
            size_t lit = 1;
            while (i + lit < pixel_count && lit < 128u) {
                if (i + lit + 1u < pixel_count &&
                    memcmp(rgba + (i + lit) * 4u, rgba + (i + lit + 1u) * 4u, 4u) == 0) {
                    break;
                }
                lit++;
            }
            if (pos + 1u + lit * 4u > out_cap) {
                return 0;
            }
            out[pos++] = (uint8_t)(lit - 1u);
            memcpy(out + pos, rgba + i * 4u, lit * 4u);
            pos += lit * 4u;
            i += lit;
        }
    }

    return pos;
}

/**
 * @brief Zero-dependency RGBA32 pixel run-length decoder with strict bounds checks.
 *
 * @return 1 iff decoded pixel count exactly equals expected_pixels, else 0.
 */
static inline int flux_cursor_rle_decode(const uint8_t *in, size_t in_len, uint8_t *rgba_out, size_t expected_pixels) {
    size_t in_pos = 0;
    size_t out_px = 0;
    if (!in || !rgba_out) {
        return 0;
    }

    while (in_pos < in_len) {
        uint8_t b = in[in_pos++];
        size_t count = (size_t)(b & 0x7Fu) + 1u;
        if (out_px + count > expected_pixels) {
            return 0;
        }
        if (b & 0x80u) {
            if (in_pos + 4u > in_len) {
                return 0;
            }
            const uint8_t *px = in + in_pos;
            in_pos += 4u;
            size_t k;
            for (k = 0; k < count; k++) {
                memcpy(rgba_out + (out_px + k) * 4u, px, 4u);
            }
            out_px += count;
        } else {
            size_t bytes = count * 4u;
            if (in_pos + bytes > in_len) {
                return 0;
            }
            memcpy(rgba_out + out_px * 4u, in + in_pos, bytes);
            in_pos += bytes;
            out_px += count;
        }
    }

    return out_px == expected_pixels ? 1 : 0;
}

#ifdef __cplusplus
}
#endif
