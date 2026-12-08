import { StyleSheet, View } from 'react-native';

import {
  AppText,
  DateOfBirthField,
  FieldErrorText,
  FormSection,
  OptionRows,
  TextField,
  ToggleRow,
} from '@/components';
import { spacing } from '@/design';
import {
  PROFILE_CATALOG,
  PROFILE_LIMITS as L,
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
}: Props) {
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
      <DateOfBirthField
        value={values.birthDate}
        onChange={(birthDate) => onChange({ birthDate })}
        error={birthError ? birthDateMessage(birthError.code, values.birthDate) : null}
        today={today}
        testID="field-birthDate"
      />
      <TextField
        label="Ciudad"
        value={values.city}
        onChangeText={(city) => onChange({ city })}
        maxLength={L.cityMax}
        optional={!roles?.seeking}
        error={fieldMessage(errors, 'basics.city')}
        onBlur={() => onTouch?.('city')}
        helper="Solo la ciudad, nunca tu ubicación exacta."
        testID="field-city"
      />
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

const styles = StyleSheet.create({ wrap: { gap: spacing.xl } });
