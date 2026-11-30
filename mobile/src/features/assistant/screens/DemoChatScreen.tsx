import { useRouter } from 'expo-router';
import { ChatSurface } from '../components/ChatSurface';
import { useDemoChat } from '../model/useDemoChat';

export function DemoChatScreen() {
  const router = useRouter();
  const { messages, thinking, send } = useDemoChat();

  return (
    <ChatSurface
      title="Demo sohbet"
      messages={messages}
      status={thinking ? 'thinking' : undefined}
      onBack={() => router.dismissTo('/conversations')}
      onSend={send}
    />
  );
}
