import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Checkbox, DatePicker, Form, Input, InputNumber, Modal, Radio, Select } from "antd";
import dayjs, { Dayjs } from "dayjs";
import { useEffect } from "react";

import { referenceApi } from "../api/endpoints";
import type { Species } from "../api/types";
import { Pet, petApi, PetInput } from "../api/workflow";
import { ADULT_SIZE, ENVIRONMENT, SPECIES } from "../lib/labels";
import { useApiError } from "../lib/useApiError";

type FormValues = Omit<PetInput, "birth_date"> & { birth_date: Dayjs; species: Species };

/** 新增或編輯寵物基本資料。物種只用來縮小品種選單——資料庫中物種由品種決定。 */
export function PetFormModal({ open, pet, onClose }: { open: boolean; pet?: Pet; onClose: () => void }) {
  const [form] = Form.useForm<FormValues>();
  const species = Form.useWatch("species", form);
  const queryClient = useQueryClient();
  const onError = useApiError();

  const breeds = useQuery({
    queryKey: ["breeds", species],
    queryFn: () => referenceApi.breeds(species),
    enabled: open && !!species,
    staleTime: Infinity,
  });

  useEffect(() => {
    if (!open) return;
    form.resetFields();
    if (pet) {
      form.setFieldsValue({ ...pet, birth_date: dayjs(pet.birth_date) });
    } else {
      form.setFieldsValue({ species: "DOG", sex: "M", neutered: "N", activity_level: "MEDIUM", birth_estimated: false });
    }
  }, [open, pet, form]);

  const save = useMutation({
    mutationFn: ({ species: _species, birth_date, ...rest }: FormValues) => {
      // 成年後體型只有犬需要；貓一律送出空值
      // 選填欄位清空時送出 null（後端會清除原本的值）
      const body = { ...rest, adult_size: species === "DOG" ? rest.adult_size ?? null : null,
                     environment: rest.environment ?? null,
                     expected_adult_weight_kg: rest.expected_adult_weight_kg ?? null,
                     birth_date: birth_date.format("YYYY-MM-DD") };
      return pet ? petApi.update(pet.pet_id, body) : petApi.create(body);
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["pets"] });
      void queryClient.invalidateQueries({ queryKey: ["pet"] });
      onClose();
    },
    onError,
  });

  return (
    <Modal
      title={pet ? "編輯寵物資料" : "新增寵物"}
      open={open}
      onCancel={onClose}
      onOk={() => form.submit()}
      confirmLoading={save.isPending}
      okText="儲存"
      cancelText="取消"
      destroyOnHidden
    >
      <Form form={form} layout="vertical" onFinish={save.mutate}>
        <Form.Item name="pet_name" label="名字" rules={[{ required: true, message: "請輸入名字" }, { max: 30 }]}>
          <Input />
        </Form.Item>
        <Form.Item name="species" label="物種">
          <Radio.Group
            optionType="button"
            options={Object.entries(SPECIES).map(([value, label]) => ({ value, label }))}
            onChange={() => form.setFieldValue("breed_id", undefined)}
          />
        </Form.Item>
        <Form.Item name="breed_id" label="品種" rules={[{ required: true, message: "請選擇品種（混種請選米克斯）" }]}>
          <Select
            showSearch
            optionFilterProp="label"
            loading={breeds.isLoading}
            placeholder="混種請選米克斯"
            options={breeds.data?.map((b) => ({ value: b.breed_id, label: b.breed_name }))}
          />
        </Form.Item>
        <Form.Item name="sex" label="性別">
          <Radio.Group options={[{ value: "M", label: "公" }, { value: "F", label: "母" }, { value: "N", label: "未知" }]} />
        </Form.Item>
        <Form.Item name="birth_date" label="出生日期" rules={[{ required: true, message: "請選擇出生日期" }]}>
          <DatePicker style={{ width: "100%" }} disabledDate={(d) => d.isAfter(dayjs())} />
        </Form.Item>
        <Form.Item name="birth_estimated" valuePropName="checked">
          <Checkbox>出生日期是估計值</Checkbox>
        </Form.Item>
        <Form.Item name="neutered" label="是否絕育">
          <Radio.Group options={[{ value: "T", label: "已絕育" }, { value: "F", label: "未絕育" }, { value: "N", label: "未知" }]} />
        </Form.Item>
        {species === "DOG" && (
          <Form.Item name="adult_size" label="成年後體型"
            extra="官網產品依成犬體型劃分適用範圍。未滿一歲的犬必須填寫才能取得推薦；成犬會依最新體重推算。">
            <Select allowClear placeholder="不確定可先留空"
              options={Object.entries(ADULT_SIZE).map(([value, label]) => ({ value, label }))} />
          </Form.Item>
        )}
        <Form.Item name="expected_adult_weight_kg" label="預期成年體重（選填）"
          extra="幼犬、幼貓查官網餵食表時使用；犬同時填了成年後體型時，體重須落在該體型範圍內。">
          <InputNumber min={0.1} max={99.9} step={0.5} precision={1} suffix="公斤" style={{ width: "100%" }}
            placeholder="不確定可留空" />
        </Form.Item>
        <Form.Item name="activity_level" label="活動量">
          <Radio.Group options={[{ value: "LOW", label: "低" }, { value: "MEDIUM", label: "中" }, { value: "HIGH", label: "高" }]} />
        </Form.Item>
        <Form.Item name="environment" label="生活環境"
          extra="室內專用配方只推薦給室內飼養的寵物；未填寫時不推薦室內專用配方。">
          <Select allowClear placeholder="未知"
            options={Object.entries(ENVIRONMENT).map(([value, label]) => ({ value, label }))} />
        </Form.Item>
      </Form>
    </Modal>
  );
}
