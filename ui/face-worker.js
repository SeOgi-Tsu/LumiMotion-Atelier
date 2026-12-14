/* Frames are consumed in this worker. Only scalar controls return to the UI. */
'use strict';
importScripts('/ui/face-map.js');
let detector;
self.onmessage = async ({ data }) => {
  if (data.kind === 'init') {
    try {
      const { FilesetResolver, FaceLandmarker } = await import('/face-runtime/vision_bundle.mjs');
      const wasm = await FilesetResolver.forVisionTasks(new URL('/face-runtime', self.location.href).href);
      detector = await FaceLandmarker.createFromOptions(wasm, {
        baseOptions: {
          modelAssetPath: new URL('/face-runtime/face_landmarker.task', self.location.href).href,
          delegate: 'CPU',
        },
        runningMode: 'VIDEO',
        numFaces: 1,
        outputFaceBlendshapes: true,
        outputFacialTransformationMatrixes: true,
        minFaceDetectionConfidence: 0.55,
        minFacePresenceConfidence: 0.52,
        minTrackingConfidence: 0.52,
      });
      postMessage({ kind: 'ready' });
    } catch (error) {
      postMessage({ kind: 'error', phase: 'init', message: String(error?.message || error).slice(0, 180) });
    }
    return;
  }
  if (data.kind !== 'frame') return;
  try {
    const result = detector.detectForVideo(data.frame, data.t);
    postMessage({ kind: 'sample', t: data.t, sample: LumiFace.read(result) });
  } catch (error) {
    postMessage({ kind: 'error', phase: 'detect', message: String(error?.message || error).slice(0, 180) });
  } finally {
    data.frame?.close();
  }
};
