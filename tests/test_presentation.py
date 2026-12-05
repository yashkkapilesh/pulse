from productpulse.render.presentation import enhance_html


def test_navigation_preserves_report_and_csp():
    original = (
        '<html><head><meta http-equiv="Content-Security-Policy" content="script-src none">'
        '</head><body><h2>Evidence &amp; decisions</h2>'
        '<table><tr><th>Claim</th></tr></table></body></html>'
    )
    result=enhance_html(original)
    assert 'aria-label="Report sections"' in result
    assert 'href="#report-section-1"' in result
    assert 'scope="col"' in result
    assert 'script-src none' in result
    assert '<script' not in result
    assert enhance_html(result)==result


def test_navigation_escapes_labels_and_keeps_existing_anchors():
    result = enhance_html(
        '<html><head></head><body><h2 id="existing">'
        '&lt;img src=x onerror=alert(1)&gt;</h2><h2>Next</h2></body></html>'
    )
    assert 'href="#existing"' in result
    assert '<img src=x' not in result
    assert 'id="report-section-2"' in result
