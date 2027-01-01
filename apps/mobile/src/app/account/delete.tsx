import { DeleteAccountScreen } from '@/features/account';

// Sin `AccountGate`: la confirmación debe verse tras cerrar la sesión; la pantalla redirige ella
// misma cuando no hay sesión ni eliminación reciente.
export default DeleteAccountScreen;
