import { useRouter } from 'expo-router';
import { useServerAction } from '../../../shared/state/useServerAction';
import { startChat } from '../services/chatApi';

export function useStartChat() {
  const router = useRouter();
  const { busy, run } = useServerAction();

  return {
    busy,
    start: () => void run(startChat, (chat) => router.push(`/chat/${chat.id}`)),
  };
}
