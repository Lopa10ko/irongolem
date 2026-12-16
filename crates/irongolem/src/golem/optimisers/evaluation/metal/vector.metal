#include <metal_stdlib>
using namespace metal;

// GROUPS is specialized when the evaluator is built. Every lane evaluates
// four samples with one instruction decode. Short programs use fewer slots.
template<uint Capacity>
inline float4 predict(device const uint *ops, uint count, float4 x) {
    float4 slots[Capacity];
    slots[0] = x;
    for (uint j = 0; j < count; ++j) {
        uint word = ops[j];
        float4 a = slots[(word >> 8) & 255];
        float4 b = slots[word >> 16];
        float4 y = a;
        switch (word & 255) {
            case 1: y = a * a; break;
            case 2: y = a * 2.0f; break;
            case 3: y = a + 1.0f; break;
            case 4: y = a * 0.5f; break;
            case 5: y = -a; break;
            case 6: y = a + b; break;
            case 7: y = a - b; break;
            case 8: y = a * b; break;
        }
        slots[j + 1] = y;
    }
    return slots[count];
}

// Only lane zero consumes the final sum.
inline float reduce_group(float sum, uint lane, uint width, threadgroup float *partial) {
    float subtotal = simd_sum(sum);
    if (lane % width == 0) partial[lane / width] = subtotal;
    threadgroup_barrier(mem_flags::mem_threadgroup);
    float total = 0.0f;
    if (lane == 0) {
        for (uint i = 0; i < 64; i += width) total += partial[i / width];
    }
    return total;
}

kernel void regression(device uint *words [[buffer(0)]],
                       uint3 group [[threadgroup_position_in_grid]],
                       uint lane [[thread_index_in_threadgroup]],
                       uint width [[threads_per_simdgroup]]) {
    uint g = group.x;
    uint samples = words[0];
    uint graphs = words[1];
    device const uint *offsets = words + 2;
    device const uint *programs = offsets + graphs + 1;
    device const uint *pairs = programs + offsets[graphs];
    uint start = offsets[g];
    uint count = offsets[g + 1] - start;
    float4 sum = 0.0f;
    for (uint base = group.y * 256 + lane; base < samples; base += 256 * GROUPS) {
        uint4 idx = base + uint4(0,64,128,192);
        float4 x = 0.0f, target = 0.0f;
        #pragma unroll
        for (uint j = 0; j < 4; ++j) {
            if (idx[j] < samples) {
                x[j] = as_type<float>(pairs[2 * idx[j]]);
                target[j] = as_type<float>(pairs[2 * idx[j] + 1]);
            }
        }
        float4 y = count <= 7 ? predict<8>(programs + start,count,x)
                              : predict<33>(programs + start,count,x);
        float4 error = y - target;
        sum += select(float4(0.0f), error * error, idx < samples);
    }
    threadgroup float partial[64];
    float total = reduce_group((sum.x + sum.z) + (sum.y + sum.w), lane, width, partial);
    if (lane == 0) {
        uint dst = 3 + graphs + offsets[graphs] + 2 * samples;
#if GROUPS == 1
        words[dst + 2 * g] = as_type<uint>(total / float(samples));
        words[dst + 2 * g + 1] = as_type<uint>(float(count));
#else
        words[dst + 2 * graphs + g * GROUPS + group.y] = as_type<uint>(total);
#endif
    }
}

#if GROUPS > 1
kernel void merge_losses(device uint *words [[buffer(0)]],
                         uint3 group [[threadgroup_position_in_grid]],
                         uint lane [[thread_index_in_threadgroup]],
                         uint width [[threads_per_simdgroup]]) {
    uint g = group.x;
    uint graphs = words[1];
    device const uint *offsets = words + 2;
    uint dst = 3 + graphs + offsets[graphs] + 2 * words[0];
    float value = 0.0f;
    if (lane < GROUPS) value = as_type<float>(words[dst + 2 * graphs + g * GROUPS + lane]);
    threadgroup float partial[64];
    float total = reduce_group(value, lane, width, partial);
    if (lane == 0) {
        words[dst + 2 * g] = as_type<uint>(total / float(words[0]));
        words[dst + 2 * g + 1] = as_type<uint>(float(offsets[g+1] - offsets[g]));
    }
}
#endif
