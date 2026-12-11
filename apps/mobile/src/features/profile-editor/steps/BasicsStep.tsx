import { StyleSheet, View } from 'react-native';

import {
  AppText,
  CityField,
  DateOfBirthField,
  FieldErrorText,
  FormSection,
  OptionRows,
  TextField,
  ToggleRow,
} from '@/components';
import { spacing } from '@/design';
import { useRepositories } from '@/data/DataSourceProvider';
import {
  PROFILE_CATALOG,
  PROFILE_LIMITS as L,
  MONTH_NAMES_ES,
  type BirthDateParts,
  type Gender,
  type RoleFlags,
} from '@/domain/profile';

import { fieldMessage } from '../formModel';
import { birthDateMessage } from '../messages';
import type { StepProps } from './types';

interface Props extends StepProps {
  /** Solo en el asistente: los modos se eligen aquí; en la edición se gestionan desde «Mis modos». */
  roles?: RoleFlags;
  onRoleChange?: (role: 'cupid' | 'seeking', enabled: boolean) => void;
  rolesError?: string | null;
  /** Cuentas: la fecha de nacimiento es de la cuenta y no se edita aquí. */
  birthDateReadOnly?: boolean;
  /** Cuentas: el género solo se pide a quien busca pareja (Cupido solo no ve este bloque). */
  showGender?: boolean;
}

/** «15 de junio de 1995» a partir de las partes del formulario, o null si no está completa. */
function longDate(parts: BirthDateParts): string | null {
  const month = Number(parts.month);
  if (!parts.day || !parts.year || !month) return null;
  return `${Number(parts.day)} de ${(MONTH_NAMES_ES[month - 1] ?? '').toLowerCase()} de ${parts.year}`;
}

const GENDER_OPTIONS = PROFILE_CATALOG.genders.map((g) => ({ id: g.id, label: g.label }));

export function BasicsStep({
  values,
  onChange,
  errors,
  today,
  onTouch,
  roles,
  onRoleChange,
  rolesError,
  birthDateReadOnly = false,
  showGender = true,
}: Props) {
  const { me } = useRepositories();
  const birthError = errors.find((e) => e.field === 'basics.birthDate');
  return (
    <View style={styles.wrap} testID="step-basics">
      <TextField
        label="Nombre de pila"
        value={values.firstName}
        onChangeText={(firstName) => onChange({ firstName })}
        maxLength={L.firstNameMax}
        error={fieldMessage(errors, 'basics.firstName')}
        onBlur={() => onTouch?.('firstName')}
        helper="Sin apellidos."
        autoComplete="given-name"
        testID="field-firstName"
      />
      {birthDateReadOnly ? (
        <View style={styles.readOnly} testID="field-birthDate-readonly">
          <AppText variant="label">Fecha de nacimiento</AppText>
          <AppText variant="body">{longDate(values.birthDate) ?? 'Sin fecha en tu cuenta'}</AppText>
          <AppText variant="caption" tone="muted">
            Declarada en tu cuenta
          </AppText>
        </View>
      ) : (
        <DateOfBirthField
          value={values.birthDate}
          onChange={(birthDate) => onChange({ birthDate })}
          error={birthError ? birthDateMessage(birthError.code, values.birthDate) : null}
          today={today}
          testID="field-birthDate"
        />
      )}
      <CityField
        text={values.city}
        selectedId={values.cityId}
        onChange={({ city, cityId }) => onChange({ city, cityId })}
        search={(query) => me.searchLocalities(query)}
        maxLength={L.cityMax}
        optional={!roles?.seeking}
        error={fieldMessage(errors, 'basics.city')}
        onBlur={() => onTouch?.('city')}
        helper="Solo la ciudad, nunca tu ubicación exacta."
        testID="field-city"
      />
      {showGender ? (
        <FormSection title="Tu género" description="Privado: no se muestra en tu perfil.">
          <OptionRows
            mode="radio"
            options={GENDER_OPTIONS}
            selected={values.gender ? [values.gender] : []}
            onPress={(gender) => onChange({ gender: gender as Gender })}
            accessibilityLabel="Tu género"
            testIDPrefix="gender"
          />
          <FieldErrorText message={fieldMessage(errors, 'basics.gender')} testID="gender-error" />
        </FormSection>
      ) : null}
      {roles && onRoleChange ? (
        <FormSection title="¿Cómo quieres usar cupii?">
          <ToggleRow
            title="Cupido"
            description="Ayuda a otras personas a encontrar pareja"
            icon="sparkles"
            value={roles.cupid}
            onValueChange={(v) => onRoleChange('cupid', v)}
            testID="role-cupid"
          />
          <ToggleRow
            title="Busco pareja"
            description="Deja que la comunidad te ayude"
            icon="search"
            value={roles.seeking}
            onValueChange={(v) => onRoleChange('seeking', v)}
            testID="role-seeking"
          />
          {rolesError ? (
            <AppText variant="caption" tone="onAccentSoft" accessibilityRole="alert">
              {rolesError}
            </AppText>
          ) : null}
        </FormSection>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.xl },
  readOnly: { gap: spacing.xs },
});
