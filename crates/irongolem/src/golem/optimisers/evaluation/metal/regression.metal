#include <metal_stdlib>
using namespace metal;

// One threadgroup owns a graph and a disjoint pair of output words.
kernel void regression(device uint *words [[buffer(0)]],
                       uint3 group [[threadgroup_position_in_grid]],
                       uint lane [[thread_index_in_threadgroup]]) {
    uint g = group.x;
    uint samples = words[0];
    uint graphs = words[1];
    device const uint *offsets = words + 2;
    device const uint *programs = offsets + graphs + 1;
    device const uint *pairs = programs + offsets[graphs];
    uint start = offsets[g];
    uint count = offsets[g + 1] - start;

    float sum = 0.0f;
    for (uint i = lane; i < samples; i += 256) {
        float slots[33];
        slots[0] = as_type<float>(pairs[2 * i]);
        for (uint j = 0; j < count; ++j) {
            uint word = programs[start + j];
            float a = slots[(word >> 8) & 255];
            float b = slots[word >> 16];
            float y = a;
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
        float error = slots[count] - as_type<float>(pairs[2 * i + 1]);
        sum += error * error;
    }
    threadgroup float partial[256];
    partial[lane] = sum;
    for (uint stride = 128; stride; stride >>= 1) {
        threadgroup_barrier(mem_flags::mem_threadgroup);
        if (lane < stride) partial[lane] += partial[lane + stride];
    }
    if (lane == 0) {
        uint dst = 3 + graphs + offsets[graphs] + 2 * samples + 2 * g;
        words[dst] = as_type<uint>(partial[0] / float(samples));
        words[dst + 1] = as_type<uint>(float(count));
    }
}
