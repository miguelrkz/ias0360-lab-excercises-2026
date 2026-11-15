# Models Comparison Table (Float32 & INT8 Quantized)

| Optimizations / optimization method | inference average speed* | memory size** (parameters + model) | validation accuracy | your own data accuracy (10 digits/5 gestures) |
|---|---|---|---|---|
| Initial model (Baseline MLP Float32) | 0.006 ms | 68,270 params (269.2 KB) | 97.58% | 100% (10/10) |
| Initial model (Baseline MLP INT8 Quantized) | 0.002 ms | 68,270 params (74.2 KB) | 97.47% | 100% (10/10) |
| Best Accuracy Optimized (Baseline MLP Float32) | 0.006 ms | 68,270 params (270.2 KB) | 97.58% | 100% (10/10) |
| Best Accuracy Optimized (Baseline MLP INT8 Quantized) | 0.002 ms | 68,270 params (75.1 KB) | 97.64% | 100% (10/10) |
| MobileNet-MCU (Float32) | 0.027 ms | 1,922 params (11.9 KB) | 91.40% | 60% (6/10) |
| MobileNet-MCU (INT8 Quantized) | 0.033 ms | 1,922 params (9.8 KB) | 90.22% | 50% (5/10) |
| SqueezeNet-MCU (Float32) | 0.013 ms | 3,862 params (20.5 KB) | 85.93% | 80% (8/10) |
| SqueezeNet-MCU (INT8 Quantized) | 0.011 ms | 3,862 params (12.7 KB) | 85.96% | 80% (8/10) |

\* your own data (10 digits) total prediction time divided by 10  
\*\* model.summary()
