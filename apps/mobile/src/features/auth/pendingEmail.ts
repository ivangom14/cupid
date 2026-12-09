/**
 * Registro o verificación en curso (solo memoria; nunca persistido ni en la URL): correo, contraseña
 * (el servidor exige ambos al verificar) y un aviso opcional. `setPendingEmail(null)` lo borra todo.
 */
let pendingEmail: string | null = null;
let pendingPassword: string | null = null;
let pendingNotice: string | null = null;

export const getPendingEmail = () => pendingEmail;
export const getPendingPassword = () => pendingPassword;
export const getPendingNotice = () => pendingNotice;

export const setPendingEmail = (email: string | null) => {
  pendingEmail = email;
  if (email === null) {
    pendingPassword = null;
    pendingNotice = null;
  }
};

export const setPendingCredentials = (email: string, password: string, notice?: string) => {
  pendingEmail = email;
  pendingPassword = password;
  pendingNotice = notice ?? null;
};
