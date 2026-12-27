import importlib.util
from pathlib import Path

import pytest
from PIL import Image
from openpyxl import load_workbook

from reviewguard.image_compare import compare_images
from reviewguard.src_data.collection_store import collection_xlsx


def test_image_comparison_and_xlsx_roundtrip(tmp_path):
    raw = tmp_path/'data/raw'
    raw.mkdir(parents=True)
    customer = tmp_path/'cus_img/cus-1-1.png'
    product = tmp_path/'product_img/product-1.png'
    for path in (customer, product):
        path.parent.mkdir(exist_ok=True)
        picture = Image.new('RGB',(16,16),'white')
        for x in range(8):
            for y in range(16):picture.putpixel((x,y),(0,0,0))
        picture.save(path)
    result = compare_images([customer],[product])
    assert result.model == 'ahash64'
    assert result.similarity_score == 1
    assert result.status == 'uncertain'  # No invented threshold or automatic label.
    assert compare_images([], [product]).status == 'no_review_image'
    assert compare_images([tmp_path/'missing.png'], [product]).status == 'processing_error'
    source = raw/'reviews.xlsx'
    source.write_bytes(collection_xlsx([
        dict(review_id='cus-1-1',review_text='=Áo đẹp, hình in rõ 😀',main_label='trustworthy',
             second_main_label='uncertain',adjudicated_label='trustworthy',
             review_image_uris=['../../cus_img/cus-1-1.png'],seller_product_uris=['../../product_img/product-1.png']),
        dict(review_id='cus-2-1',review_text='Không có ảnh',seller_product_uris=['../../product_img/product-1.png'])
    ]))
    original=source.read_bytes()
    spec=importlib.util.spec_from_file_location('compare_cli',Path(__file__).parents[1]/'scripts/compare_review_images.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    output=tmp_path/'results/compared.xlsx'
    summary=module.compare_csv(source,output)
    assert summary == {'records':2,'uncertain':1,'no_review_image':1}
    assert source.read_bytes()==original
    workbook=load_workbook(output)
    rows=list(workbook.active.values)
    record=dict(zip(rows[0],rows[1]))
    assert record['Văn bản đánh giá đã xác nhận']=='=Áo đẹp, hình in rõ 😀'
    assert record['Nhãn chính người thứ hai']=='uncertain'
    assert record['Nhãn cuối sau phân xử']=='trustworthy'
    assert (output.parent/record['Đường dẫn ảnh review']).resolve()==customer
    assert (output.parent/record['Ảnh tham chiếu shop khớp nhất']).resolve()==product
    assert not any(cell.data_type=='f' for row in workbook.active for cell in row)
    workbook.close()
    with pytest.raises(ValueError):module.compare_csv(source,source)


def test_dedup_threshold_and_missing_candidate(tmp_path):
    from reviewguard.src_data.image_dedup import find_duplicate, product_image_similarity
    paths=[]
    for i,color in enumerate([100,120,130]):
        path=tmp_path/f'{i}.png'
        Image.new('RGB',(32,32),(color,color,color)).save(path)
        paths.append(path)
    assert product_image_similarity(paths[0],paths[1])>=.9
    assert product_image_similarity(paths[0],paths[2])<.9
    assert find_duplicate(paths[1],[('missing',tmp_path/'missing.png'),('original',paths[0])])[0]=='original'
    assert find_duplicate(paths[2],[('original',paths[0])]) is None
