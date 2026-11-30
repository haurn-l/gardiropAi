import { Redirect } from 'expo-router';
import { chatDemoEnabled } from '../../features/assistant/model/demoChat';
import { DemoChatScreen } from '../../features/assistant/screens/DemoChatScreen';

export default function DemoChatRoute() {
  return chatDemoEnabled ? <DemoChatScreen /> : <Redirect href="/conversations" />;
}
