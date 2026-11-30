import { getCapture } from '../model/captureDraft';
import { discardCapture } from './upload';
import { discardVisionCapture } from './visionCapture';

export function discardActiveCapture(capture = getCapture()) {
  return capture?.vision ? discardVisionCapture(capture.vision) : discardCapture(capture);
}
