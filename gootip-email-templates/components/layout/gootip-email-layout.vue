<script setup lang="ts">
defineProps<{
  preheader: string;
}>();
</script>

<template>
  <Layout aria-label="Gootip email" body-class="bg-stone-100 font-sans">
    <Preheader>{{ preheader }}</Preheader>
    <Container class="mx-auto max-w-xl px-6 py-10">
      <Section class="rounded-2xl bg-white px-8 py-8">
        <Section class="mb-8">
          <Heading level="2" class="m-0 text-center text-xl font-semibold text-stone-900">
            Gootip
          </Heading>
        </Section>
        <slot />
        <Hr class="my-8 bg-stone-200" />
        <Text class="m-0 text-center text-xs text-stone-500">
          Gootip content management
        </Text>
      </Section>
    </Container>
  </Layout>
</template>
