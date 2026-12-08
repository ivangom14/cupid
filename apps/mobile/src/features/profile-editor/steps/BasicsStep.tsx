import { StyleSheet, View } from 'react-native';

import {
  AppText,
  ChoiceChips,
  DateOfBirthField,
  FormSection,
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
  roles,
  onRoleChange,
  rolesError,
}: Props) {
  return (
    <View style={styles.wrap} testID="step-basics">
      <TextField
        label="Nombre de pila"
        value={values.firstName}
        onChangeText={(firstName) => onChange({ firstName })}
        maxLength={L.firstNameMax}
        error={fieldMessage(errors, 'basics.firstName')}
        helper="Sin apellidos."
        autoComplete="given-name"
        testID="field-firstName"
      />
      <DateOfBirthField
        value={values.birthDate}
        onChange={(birthDate) => onChange({ birthDate })}
        error={fieldMessage(errors, 'basics.birthDate')}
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
        helper="Solo la ciudad, nunca tu ubicación exacta."
        testID="field-city"
      />
      <FormSection title="Género">
        <ChoiceChips
          mode="single"
          options={GENDER_OPTIONS}
          selected={values.gender ? [values.gender] : []}
          onChange={([gender]) => onChange({ gender: (gender as Gender | undefined) ?? null })}
          accessibilityLabel="Género"
          testIDPrefix="gender"
        />
        <AppText variant="caption" tone="muted">
          Privado: no se muestra en tu perfil
        </AppText>
        {fieldMessage(errors, 'basics.gender') ? (
          <AppText variant="caption" tone="onAccentSoft" accessibilityRole="alert">
            {fieldMessage(errors, 'basics.gender')}
          </AppText>
        ) : null}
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
